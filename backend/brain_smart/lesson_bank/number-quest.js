/*
 * Number Quest as a module (schema 4, pack bs4-2026-12-11).
 *
 * Find 1 to 50 in order on a slowly turning board in 60 seconds. The board is
 * the one in Play_Number_Quest.html (bs18-number-quest): 50 places on a
 * centre spot and four rings, turning clockwise at 2.25 degrees a second,
 * with a 23 px hit radius on a 720 x 1280 screen, 4 s to get ready and a
 * 60 s hunt. For PL-2 and above; every eligible level uses 1 to 50.
 *
 *   createBoard(seed, level)  the board for a run, the same for the same seed
 *   start(board)              a new run
 *   tap(state, x, y, ms)      {correct, number, state}: was it the next number?
 *   results(state)            {highest, completionMs, taps}: taps are
 *                             {n, t, x, y} with t in ms from the hunt's start,
 *                             so a server can check them from the seed
 *   render(ctx, state, ms, logo)  draws the board and the 60 s timer; it never
 *                             shows where the next number is
 *   position(board, n, huntMs) where number n is at that moment
 *
 * ms is always time since the run started (the hunt starts at readyMs).
 * The random numbers are the pack's own (FNV-1a seed, the same generator as
 * worksheet-bank.js), written out so any server can repeat them.
 */
(function(root,factory){
  const api=factory();
  if(typeof module==="object"&&module.exports)module.exports=api;
  else root.NumberQuest=api;
})(globalThis,function(){
  "use strict";
  const VERSION=4;
  const PACK_VERSION="bs4-2026-12-11";
  const LEVELS=["PL-2","PL-3","PL-4","IM-1","IM-2","IM-3","IM-4","MM-1","MM-2"];
  const spec={
    width:720,height:1280,centerX:360,centerY:653,hitRadius:23,degreesPerSecond:2.25,
    readyMs:4000,huntMs:60000,doneMs:2000,first:1,last:50,
    // The 50 places exactly as Play_Number_Quest.html has them: [radius px,
    // angle in degrees clockwise from the right, screen y down]. One centre
    // spot, then rings of 6, 11, 14 and 18.
    places:[
      [0,0.0],[64,-90.0],[64,-30.0],[64,30.0],[64,90.0],
      [64,150.0],[64,210.0],[126,-70.0],[126,-37.27272727],[126,-4.54545455],
      [126,28.18181818],[126,60.90909091],[126,93.63636364],[126,126.36363636],[126,159.09090909],
      [126,191.81818182],[126,224.54545455],[126,257.27272727],[189,-80.0],[189,-54.28571429],
      [189,-28.57142857],[189,-2.85714286],[189,22.85714286],[189,48.57142857],[189,74.28571429],
      [189,100.0],[189,125.71428571],[189,151.42857143],[189,177.14285714],[189,202.85714286],
      [189,228.57142857],[189,254.28571429],[252,-85.0],[252,-65.0],[252,-45.0],
      [252,-25.0],[252,-5.0],[252,15.0],[252,35.0],[252,55.0],
      [252,75.0],[252,95.0],[252,115.0],[252,135.0],[252,155.0],
      [252,175.0],[252,195.0],[252,215.0],[252,235.0],[252,255.0],
    ].map(([radius,angle])=>({radius,angle})),
  };
  const RING_COLOURS=["#ffd87e","#72daff","#93f6c3","#ff9fd0","#c4a8ff"];

  function hash(value){
    let n=2166136261;
    for(const x of String(value))n=Math.imul(n^x.codePointAt(0),16777619);
    return n>>>0;
  }
  function random(seed){
    let state=hash(seed);
    const next=()=>{
      state=(state+0x6d2b79f5)|0;
      let x=Math.imul(state^(state>>>15),state|1);
      x^=x+Math.imul(x^(x>>>7),x|61);
      return ((x^(x>>>14))>>>0)/4294967296;
    };
    return {int:(min,max)=>min+Math.floor(next()*(max-min+1))};
  }

  function createBoard(seed,level){
    if(!LEVELS.includes(level))throw new RangeError("Number Quest is for PL-2 and above.");
    const rng=random("number-quest|"+seed);
    const numbers=Array.from({length:spec.last-spec.first+1},(_,i)=>spec.first+i);
    for(let i=numbers.length-1;i>0;i--){const j=rng.int(0,i);[numbers[i],numbers[j]]=[numbers[j],numbers[i]];}
    const turn=rng.int(0,359);
    return {
      seed:String(seed),level,version:VERSION,pack_version:PACK_VERSION,
      width:spec.width,height:spec.height,centerX:spec.centerX,centerY:spec.centerY,hitRadius:spec.hitRadius,
      degreesPerSecond:spec.degreesPerSecond,readyMs:spec.readyMs,huntMs:spec.huntMs,doneMs:spec.doneMs,
      first:spec.first,last:spec.last,turn,
      cells:numbers.map((number,i)=>({number,radius:spec.places[i].radius,angle:+(spec.places[i].angle+turn).toFixed(8)})),
    };
  }
  function position(board,n,huntMs){
    const cell=board.cells.find(c=>c.number===n);
    const a=(cell.angle+(huntMs/1000)*board.degreesPerSecond)*Math.PI/180;
    return {x:board.centerX+cell.radius*Math.cos(a),y:board.centerY+cell.radius*Math.sin(a)};
  }
  function start(board){return {board,found:0,taps:[],log:[],misses:0,flashes:[]};}
  function tap(state,x,y,ms){
    const b=state.board;
    const huntMs=ms-b.readyMs;
    if(huntMs<0||state.found>=b.last)return {correct:false,number:null,state};
    if(huntMs>=b.huntMs){
      // At or after the end (0 <= t < hunt): logged, never counted.
      return {correct:false,number:null,state:{...state,log:[...(state.log||[]),{t:Math.round(huntMs),x:+x.toFixed(1),y:+y.toFixed(1),n:null,result:"late"}]}};
    }
    // The number under the finger, if any (the nearest within reach).
    let under=null,best=Infinity;
    for(const c of b.cells){
      const p=position(b,c.number,huntMs);
      const d=Math.hypot(x-p.x,y-p.y);
      if(d<=b.hitRadius&&d<best){best=d;under=c.number;}
    }
    const wanted=b.first+state.found;
    const correct=under===wanted;
    const flash={x,y,ms,good:correct};
    // Every tap is logged, found or not (guide p10), for the server's replay.
    const entry={t:Math.round(huntMs),x:+x.toFixed(1),y:+y.toFixed(1),n:correct?wanted:under,result:correct?"hit":under===null?"miss":"wrong"};
    const log=[...(state.log||[]),entry];
    const next=correct
      ?{...state,found:state.found+1,taps:[...state.taps,{n:wanted,t:entry.t,x:entry.x,y:entry.y}],log,flashes:[...state.flashes.slice(-5),flash]}
      :{...state,misses:state.misses+1,log,flashes:[...state.flashes.slice(-5),flash]};
    return {correct,number:under,state:next};
  }
  function results(state){
    const highest=state.found;
    return {highest,completionMs:highest===state.board.last?state.taps[state.taps.length-1].t:null,taps:state.taps.slice(),log:(state.log||[]).slice()};
  }

  function roundRect(ctx,x,y,w,h,r){
    ctx.beginPath();ctx.moveTo(x+r,y);
    ctx.arcTo(x+w,y,x+w,y+h,r);ctx.arcTo(x+w,y+h,x,y+h,r);ctx.arcTo(x,y+h,x,y,r);ctx.arcTo(x,y,x+w,y,r);
    ctx.closePath();
  }
  function render(ctx,state,ms,logo){
    const b=state.board,W=b.width,H=b.height;
    ctx.setTransform(ctx.canvas.width/W,0,0,ctx.canvas.height/H,0,0);
    const huntMs=ms-b.readyMs,found=state.found;
    const sky=ctx.createLinearGradient(0,0,0,H);
    sky.addColorStop(0,"#172a4d");sky.addColorStop(1,"#22163f");
    ctx.fillStyle=sky;ctx.fillRect(0,0,W,H);
    if(logo&&logo.naturalWidth){
      ctx.fillStyle="#ffffff";roundRect(ctx,36,44,168,72,16);ctx.fill();
      const s=Math.min(148/logo.naturalWidth,56/logo.naturalHeight);
      ctx.drawImage(logo,36+(168-logo.naturalWidth*s)/2,44+(72-logo.naturalHeight*s)/2,logo.naturalWidth*s,logo.naturalHeight*s);
    }
    ctx.textBaseline="alphabetic";ctx.textAlign="left";
    ctx.fillStyle="#ffffff";ctx.font="800 30px 'Open Sans', sans-serif";ctx.fillText("BRAIN SMART",226,76);
    ctx.fillStyle="#93f6c3";ctx.font="700 22px 'Open Sans', sans-serif";ctx.fillText("NUMBER QUEST",226,106);
    const ready=huntMs<0,allFound=found>=b.last,over=huntMs>=b.huntMs||allFound;
    const left=ready?b.huntMs:Math.max(0,b.huntMs-huntMs);
    ctx.fillStyle="rgba(255,255,255,0.08)";roundRect(ctx,36,150,W-72,92,20);ctx.fill();
    const tone=allFound?"#93f6c3":over?"#ff9fb4":"#72daff";
    ctx.fillStyle=tone;ctx.font="800 26px 'Open Sans', sans-serif";
    ctx.fillText(allFound?"ALL FOUND":over?"TIME'S UP":ready?"GET READY":"FIND IN ORDER",62,194);
    ctx.textAlign="right";ctx.fillStyle="#ffffff";ctx.font="800 38px 'Open Sans', sans-serif";
    const seconds=Math.ceil(left/1000);
    ctx.fillText(seconds>=60?"01:00":"00:"+String(seconds).padStart(2,"0"),W-62,198);
    ctx.fillStyle="rgba(255,255,255,0.14)";roundRect(ctx,62,214,W-124,10,5);ctx.fill();
    ctx.fillStyle=tone;roundRect(ctx,62,214,Math.max(10,(W-124)*(left/b.huntMs)),10,5);ctx.fill();
    ctx.fillStyle="rgba(10,18,38,0.55)";ctx.beginPath();ctx.arc(b.centerX,b.centerY,300,0,Math.PI*2);ctx.fill();
    ctx.strokeStyle="rgba(114,218,255,0.18)";ctx.lineWidth=2;
    for(const r of [64,126,189,252]){ctx.beginPath();ctx.arc(b.centerX,b.centerY,r,0,Math.PI*2);ctx.stroke();}
    const rings=[...new Set(b.cells.map(c=>c.radius))].sort((p,q)=>p-q);
    ctx.textAlign="center";ctx.textBaseline="middle";
    const at=Math.max(0,Math.min(huntMs,b.huntMs));
    // Every number looks the same until it is found: nothing marks the next one.
    for(const c of b.cells){
      const p=position(b,c.number,at),got=c.number<b.first+found;
      ctx.beginPath();ctx.arc(p.x,p.y,25,0,Math.PI*2);
      ctx.fillStyle=got?"rgba(147,246,195,0.16)":"#26365a";ctx.fill();
      ctx.lineWidth=3;ctx.strokeStyle=got?"rgba(147,246,195,0.55)":RING_COLOURS[rings.indexOf(c.radius)%RING_COLOURS.length];ctx.stroke();
      ctx.fillStyle=got?"rgba(255,255,255,0.35)":"#ffffff";ctx.font="800 22px 'Open Sans', sans-serif";
      ctx.fillText(String(c.number),p.x,p.y+1);
    }
    for(const f of state.flashes||[]){
      const age=(ms-f.ms)/350;
      if(age<0||age>=1)continue;
      ctx.beginPath();ctx.arc(f.x,f.y,26+age*22,0,Math.PI*2);ctx.lineWidth=5*(1-age);
      ctx.strokeStyle=f.good?"rgba(147,246,195,"+(1-age)+")":"rgba(255,120,150,"+(1-age)+")";ctx.stroke();
    }
    if(ready){
      ctx.fillStyle="rgba(16,22,42,0.55)";ctx.beginPath();ctx.arc(b.centerX,b.centerY,300,0,Math.PI*2);ctx.fill();
      ctx.fillStyle="#ffffff";ctx.font="800 120px 'Open Sans', sans-serif";
      ctx.fillText(String(Math.max(1,Math.ceil(-huntMs/1000))),b.centerX,b.centerY);
    }
    ctx.textBaseline="alphabetic";ctx.fillStyle="#93f6c3";ctx.font="800 44px 'Open Sans', sans-serif";
    ctx.fillText(found+" / "+b.last,W/2,1060);
    ctx.fillStyle="#b7c2e2";ctx.font="600 26px 'Open Sans', sans-serif";
    ctx.fillText(over?(allFound?"All 50 found!":"Time's up"):ready?"Find 1, then 2, then 3…":"Find them in order",W/2,1104);
  }
  return {VERSION,PACK_VERSION,LEVELS,spec,createBoard,position,start,tap,results,render,random,hash};
});
