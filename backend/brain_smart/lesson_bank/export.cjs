"use strict";

const fs = require("node:fs/promises");
const path = require("node:path");
const {parseArgs} = require("node:util");
const {once} = require("node:events");
const {spawn} = require("node:child_process");
const brain = require("./worksheet-bank.js");
const draw = require("./worksheet-draw.js");

const FORMAT = {width:540,height:960,fps:20};
const frameMs = 1000/FORMAT.fps;

// Schema 4 (pack bs4-2026-12-11): --band-start (MM-2 inside MM-L1 starts the
// A-Z quiz again at lesson 16: --band-start 16), --mp4-missing (render only
// clips not yet in --out), and the pack version in every manifest and key.
function canvasTools() {
  try {
    const {createCanvas,loadImage,GlobalFonts}=require("@napi-rs/canvas");
    return {createCanvas,loadImage,GlobalFonts};
  } catch (error) {
    if (error.code!=="MODULE_NOT_FOUND") throw error;
    throw new Error("Install @napi-rs/canvas to export MP4 files.");
  }
}
async function mediaTools() {
  const canvas=canvasTools();
  for (const font of ["OpenSans-Regular.ttf","OpenSans-Bold.ttf","OpenSans-ExtraBold.ttf"]) {
    const fontDir=process.env.MATHPATH_OPEN_SANS_DIR || "/usr/share/fonts/truetype/open-sans";
    canvas.GlobalFonts.registerFromPath(path.join(fontDir,font),"Open Sans");
  }
  canvas.GlobalFonts.registerFromPath(process.env.MATHPATH_EMOJI_FONT || "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf","Noto Color Emoji");
  return {...canvas,logo:await canvas.loadImage(path.join(__dirname,"mathpath-logo.png"))};
}
async function encode(challenge, file, media) {
  await fs.mkdir(path.dirname(file),{recursive:true});
  const temporary=file+".partial.mp4";
  const {width,height,fps}=FORMAT;
  const canvas=media.createCanvas(width,height),ctx=canvas.getContext("2d");
  const child=spawn("ffmpeg",[
    "-hide_banner","-loglevel","error","-y",
    "-f","rawvideo","-pixel_format","rgba","-video_size",width+"x"+height,"-framerate",String(fps),"-i","pipe:0",
    "-f","lavfi","-i","anullsrc=r=44100:cl=mono","-map","0:v","-map","1:a","-t",String(challenge.duration_ms/1000),
    "-filter_threads","1","-threads","1",
    "-c:v","libx264","-profile:v","main","-level:v","3.1","-preset","veryfast","-crf","25",
    "-pix_fmt","yuv420p","-g","40","-c:a","aac","-b:a","32k","-movflags","+faststart",
    "-metadata","title=MathPath Brain Smart | "+challenge.title,temporary,
  ],{stdio:["pipe","ignore","pipe"]});
  let stderr="", writeError;
  child.stderr.setEncoding("utf8");
  child.stderr.on("data",s=>{stderr+=s;});
  child.stdin.on("error",error=>{writeError=error;});
  const completion=once(child,"close").then(([status])=>({status}),error=>({error}));
  try {
    let bytes, previous;
    for (let ms=0;ms<challenge.duration_ms;ms+=frameMs) {
      if (writeError) throw writeError;
      const phase=draw.phaseAt(challenge,ms);
      const relative=ms-phase.start_ms;
      const moving=phase.name==="ready"||phase.name==="mask"||
        (phase.name==="watch"&&draw.animates(challenge,phase))||
        (phase.name==="done"&&relative<450);
      // Static screens are redrawn on phase changes and five times per second.
      const stamp=moving?ms:phase.name+":"+Math.floor(relative/200)+":"+Math.ceil((phase.end_ms-ms)/1000);
      if (stamp!==previous) {
        draw.render(ctx,challenge,ms,media.logo);
        bytes=canvas.data();
        previous=stamp;
      }
      if (!child.stdin.write(bytes)) await once(child.stdin,"drain");
    }
    child.stdin.end();
    const {status,error}=await completion;
    if (error || status!==0) throw new Error(stderr.trim()||error?.message||"FFmpeg exit code "+status);
    await fs.rename(temporary,file);
  } catch (error) {
    child.stdin.destroy();
    child.kill();
    await completion;
    await fs.rm(temporary,{force:true});
    throw new Error(challenge.id+": "+(stderr.trim()||error.message));
  }
}
function videoPath(c) {
  return ["lesson_videos",c.level,"lesson_"+encodeURIComponent(c.lesson),"Sheet_"+c.worksheet_number+"_"+c.format.replaceAll("-","_")+".mp4"].join("/");
}
async function exportSets({level,lessons,out,mp4,mp4Missing,jobs,lessonNumber,bandStart}) {
  const profiles=level==="all"?brain.levels.map(l=>l.code):[level];
  const options={};
  if(lessonNumber!==undefined)options.lessonNumber=Number(lessonNumber);
  if(bandStart!==undefined)options.bandStart=Number(bandStart);
  const sets=profiles.flatMap(code=>lessons.map(lesson=>brain.buildLesson(code,lesson,options)));
  const payloads=sets.map(brain.forPortal);
  const root=path.resolve(out);
  const exists=file=>fs.access(file).then(()=>true,()=>false);
  if (mp4||mp4Missing) {
    const media=await mediaTools();
    const all=sets.flatMap(set=>set.challenges);
    // --mp4-missing renders only the clips that are not there yet, so every
    // unchanged activity keeps its original video file byte for byte.
    const list=[];
    for(const c of all)if(mp4||!(await exists(path.join(root,videoPath(c)))))list.push(c);
    let next=0;
    async function worker() {
      while (next<list.length) {
        const c=list[next++];
        await encode(c,path.join(root,videoPath(c)),media);
        console.log(c.level+" / lesson "+c.lesson_number+" / sheet "+c.worksheet_number+" / "+c.title);
      }
    }
    await Promise.all(Array.from({length:Math.min(jobs,list.length)},worker));
  }
  // Every activity whose clip is present gets its video record.
  for (const {manifest} of payloads) {
    for (const c of manifest.challenges) if(await exists(path.join(root,videoPath(c)))) c.video={path:videoPath(c),...FORMAT,duration_ms:c.duration_ms};
  }
  const target=path.join(root,"portal");
  await fs.mkdir(target,{recursive:true});
  const prefix="worksheets-"+level+"-"+(lessons.length===1?encodeURIComponent(lessons[0]):lessons[0]+"-to-"+lessons.at(-1));
  const manifest={schema_version:brain.VERSION,pack_version:brain.PACK_VERSION,program:"MathPath Brain Smart",lessons:payloads.map(p=>p.manifest)};
  const key={schema_version:brain.VERSION,pack_version:brain.PACK_VERSION,lessons:payloads.map(p=>p.answer_key)};
  await fs.writeFile(path.join(target,prefix+"-manifest.json"),JSON.stringify(manifest,null,2)+"\n");
  await fs.writeFile(path.join(target,prefix+"-answer-key.json"),JSON.stringify(key,null,2)+"\n");
  console.log(sets.reduce((n,set)=>n+set.challenges.length,0)+" challenges exported to "+root);
}
function cli() {
  const {values}=parseArgs({options:{
    level:{type:"string"},lesson:{type:"string"},"lesson-number":{type:"string"},range:{type:"string"},out:{type:"string"},
    mp4:{type:"boolean",default:false},"mp4-missing":{type:"boolean",default:false},jobs:{type:"string",default:"4"},
    "band-start":{type:"string"},
  }});
  const jobs=Number(values.jobs);
  if (!values.level || (!values.lesson&&!values.range) || (values.lesson&&values.range) ||
      !values.out || !Number.isInteger(jobs) || jobs<1 || jobs>12) {
    throw new Error("Usage: node export.cjs --level PL-2 --lesson 7 --out ./lesson-export [--mp4]");
  }
  let lessons=[values.lesson];
  if(values.range){
    const match=values.range.match(/^(\d+):(\d+)$/);
    const from=Number(match?.[1]),to=Number(match?.[2]);
    if(!match||from<1||to<from||to>100000)throw new Error("Use a lesson range like 1:4.");
    lessons=Array.from({length:to-from+1},(_,i)=>String(from+i));
  }
  if(values.range&&values["lesson-number"]!==undefined)throw new Error("Use --lesson-number with a single lesson ID.");
  return exportSets({...values,jobs,lessons,lessonNumber:values["lesson-number"],bandStart:values["band-start"],mp4Missing:values["mp4-missing"]});
}
if (require.main===module) {
  Promise.resolve().then(cli).catch(error=>{console.error(error.message);process.exitCode=1;});
}
module.exports={encode,mediaTools,videoPath,exportSets,FORMAT};
