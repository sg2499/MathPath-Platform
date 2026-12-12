"use strict";
const get=id=>document.getElementById(id);
const brain=window.WorksheetBank;
const art=window.WorksheetDraw;
const classic=window.BrainSmart;
const canvas=get("screen");
const context=canvas.getContext("2d");
const brand=get("brand");
const level=get("level");
const lesson=get("lesson");
const select=get("challenge");
const play=get("play");
const form=get("response");
const next=get("next");
const shapes={star:"★",circle:"●",triangle:"▲",diamond:"◆",moon:"☾",heart:"♥"};
const arrows={up:"↑",right:"→",down:"↓",left:"←"};
const results=new Map();
let set,round,attempt,editors,raf;
const show=(id,visible)=>{get(id).hidden=!visible;};
const el=(tag,value,css)=>{
  const node=document.createElement(tag);
  if (value) node.textContent=value;
  if (css) node.className=css;
  return node;
};
function render(ms) {
  return art.render(context,round,ms,brand);
}
function buildEditor(field) {
  const group=el("fieldset");
  group.append(el("legend",field.prompt,"field-name"));
  if (field.type==="integer") {
    const input=el("input");
    Object.assign(input,{type:"number",name:field.id,min:field.min,max:field.max,step:1,inputMode:"numeric"});
    input.setAttribute("aria-label",field.prompt);
    group.append(input);
    return {group,read:()=>{
      const v=input.valueAsNumber;
      return Number.isInteger(v)&&v>=field.min&&v<=field.max?v:null;
    }};
  }
  if (field.type==="single_choice") {
    const choices=el("div","","option-list");
    const inputs=field.options.map((option,i)=>{
      const input=el("input");
      Object.assign(input,{type:"radio",name:field.id,value:option.id});
      const label=el("label","","choice");
      label.append(input);
      const optionArt=round.options?.[i];
      if(optionArt?.emoji){
        const glyph=el("span",optionArt.emoji,"choice-glyph");
        glyph.setAttribute("aria-hidden","true");
        label.append(glyph);
      }
      label.append(document.createTextNode(option.label));
      choices.append(label);
      return input;
    });
    group.append(choices);
    return {group,read:()=>inputs.find(input=>input.checked)?.value??null};
  }
  if (field.type==="short_text") {
    // Typed answer (schema 4): letters, digits, spaces, hyphen, apostrophe.
    const input=el("input");
    Object.assign(input,{type:"text",name:field.id,maxLength:field.max_length||30,autocomplete:"off",autocapitalize:"none",spellcheck:false});
    input.setAttribute("aria-label",field.prompt);
    input.placeholder=field.starts_with?"Type the whole word (starts with "+field.starts_with+")":"Type your answer";
    input.addEventListener("input",()=>{input.value=input.value.replace(/[^\p{L}\p{N} '’-]/gu,"");});
    group.append(input);
    return {group,read:()=>input.value.trim()?input.value:null};
  }
  const chosen=[];
  const slots=el("div","","slots");
  slots.setAttribute("aria-label","Selected order");
  const buttons=el("div","","tokens");
  const undo=el("button","Undo last","secondary undo");
  undo.type="button";
  const controls=[];
  function redraw() {
    slots.replaceChildren(...Array.from({length:field.length},(_,i)=>
      el("span",chosen[i]?.label||String(i+1),chosen[i]?"slot filled":"slot")));
    undo.disabled=!chosen.length;
    controls.forEach(button=>{button.disabled=chosen.length>=field.length;});
  }
  for (const token of field.tokens) {
    const button=el("button","","token");
    button.type="button";
    const kind=token.art;
    if (kind!=="tile"&&kind!=="text") {
      const shape=token.shape||token.id.toLowerCase();
      const glyph=kind==="emoji"?token.emoji:kind==="shape"?shapes[shape]:kind==="direction"?arrows[token.id]:"●";
      const icon=el("span",glyph,"token-icon");
      icon.setAttribute("aria-hidden","true");
      if (kind==="shape") icon.style.color=art.fill[token.colour||art.shapeColour[shape]];
      if (kind==="colour") icon.style.color=round.data?.mode==="words"?classic.INKS[token.id]:art.fill[token.id];
      button.append(icon);
    }
    button.append(document.createTextNode(token.label));
    button.addEventListener("click",()=>{
      if (chosen.length<field.length) chosen.push(token);
      redraw();
    });
    buttons.append(button);
    controls.push(button);
  }
  undo.addEventListener("click",()=>{chosen.pop();redraw();});
  group.append(slots,buttons,undo);
  redraw();
  return {group,read:()=>chosen.length===field.length?chosen.map(token=>token.id):null};
}
function makeEditors() {
  editors=round.fields.map(field=>({id:field.id,...buildEditor(field)}));
  get("fields").replaceChildren(...editors.map(editor=>editor.group));
}
function readResponses() {
  return Object.fromEntries(editors.map(editor=>[editor.id,editor.read()]));
}
function refreshProgress() {
  const done=set.challenges.filter(c=>results.has(c.id)).length;
  get("progress").textContent=done+" of "+set.challenges.length+" sheet challenges completed";
}
function displayRound() {
  cancelAnimationFrame(raf);
  attempt=null;
  round=set.challenges.find(c=>c.id===select.value);
  get("title").textContent=round.title;
  get("skill").textContent=round.skill;
  get("instruction").textContent=round.intro;
  get("phase-label").textContent="Ready";
  get("clock").textContent="";
  play.textContent="Start sheet challenge";
  play.disabled=false;
  makeEditors();
  ["result","response","answer-error","next"].forEach(id=>show(id,false));
  show("waiting",true);
  refreshProgress();
  render(0);
}
function loadLesson() {
  let loaded;
  try {
    loaded=brain.buildLesson(level.value,lesson.value);
    show("lesson-error",false);
  } catch (error) {
    get("lesson-error").textContent=error.message;
    show("lesson-error",true);
    return;
  }
  set=loaded;
  lesson.value=set.lesson;
  select.replaceChildren(...set.challenges.map(c=>new Option("Sheet "+c.worksheet_number+" · "+c.title,c.id)));
  displayRound();
}
function finish(responses) {
  if (!attempt || attempt.finished) return;
  attempt.finished=true;
  const points=brain.score(round.key,responses);
  results.set(round.id,points);
  get("score").textContent=points+" / "+round.key.max_points+" correct";
  get("feedback").textContent=round.key.feedback;
  show("response",false);
  show("waiting",false);
  show("result",true);
  show("next",round.index<set.challenges.length);
  refreshProgress();
}
function tick(now) {
  if (!attempt) return;
  const elapsed=Math.min(round.duration_ms,Math.max(0,now-attempt.started));
  const phase=render(elapsed);
  if (get("phase-label").textContent!==phase.label) get("phase-label").textContent=phase.label;
  const remaining=phase.name==="done"?0:Math.max(0,Math.ceil((phase.end_ms-elapsed)/1000));
  const clock=String(Math.floor(remaining/60)).padStart(2,"0")+":"+String(remaining%60).padStart(2,"0");
  if (get("clock").textContent!==clock) get("clock").textContent=clock;
  if (!attempt.finished) {
    if (phase.name==="answer") {
      show("waiting",false);
      show("response",true);
    } else if (phase.name==="done") {
      finish(readResponses());
    }
  }
  if (elapsed<round.duration_ms) raf=requestAnimationFrame(tick);
  else {
    play.disabled=false;
    play.textContent="Play again";
  }
}
play.addEventListener("click",()=>{
  cancelAnimationFrame(raf);
  makeEditors();
  for (const id of ["response","result","next","answer-error"]) show(id,false);
  show("waiting",true);
  play.disabled=true;
  attempt={started:performance.now(),finished:false};
  tick(attempt.started);
});
form.addEventListener("submit",event=>{
  event.preventDefault();
  if (!attempt||attempt.finished||art.phaseAt(round,performance.now()-attempt.started).name!=="answer") return;
  const answers=readResponses();
  if (Object.values(answers).some(value=>value===null)) {
    show("answer-error",true);
    return;
  }
  finish(answers);
});
get("lesson-form").addEventListener("submit",event=>{event.preventDefault();loadLesson();});
level.addEventListener("change",loadLesson);
select.addEventListener("change",displayRound);
next.addEventListener("click",()=>{
  select.selectedIndex=round.index;
  displayRound();
});
brand.addEventListener("load",()=>{if (round && !attempt) render(0);});
level.replaceChildren(...brain.levels.map(l=>new Option(l.code+" · "+l.name,l.code)));
loadLesson();
