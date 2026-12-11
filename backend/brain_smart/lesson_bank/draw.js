(function (root, factory) {
  const common = typeof module === "object" && module.exports;
  const api = factory(common ? require("./challenges.js") : root.BrainSmart);
  if (common) module.exports = api;
  else root.BrainSmartDraw = api;
})(globalThis, function (brain) {
  "use strict";
  const W=720,H=1280;
  const navy="#1D2544", muted="#4D5473", white="#FFFFFF";
  const themes={
    orchid:["#EEE3FF","#DAB9FB","#7138AC","#F9F3FF"],
    aqua:["#D7F6ED","#99E7CC","#00765F","#ECFFF8"],
    sky:["#DEF2FF","#A6DCFE","#115DAA","#F0F9FF"],
    rose:["#FFE5EE","#FFC0D7","#9E2863","#FFF4F7"],
    mint:["#DCF5EB","#A3E6CB","#0F785C","#F1FFF8"],
    sun:["#FFF1CE","#FFDA83","#905003","#FFFAE9"],
    plum:["#E9E6FF","#C6BBFF","#5542A8","#F4F1FF"],
  };
  const fill={blue:"#2674E9",pink:"#E750A3",gold:"#EBAB18",green:"#179C73",purple:"#9459E7",red:"#E64B61"};
  const shapeColour={star:"gold",circle:"pink",triangle:"green",diamond:"blue",moon:"purple",heart:"red"};
  const directions={up:0,right:Math.PI/2,down:Math.PI,left:3*Math.PI/2};
  const toTitle=s=>s.charAt(0).toUpperCase()+s.slice(1);
  const clamp=(t,low=0,high=1)=>Math.max(low,Math.min(high,t));
  const ease=t=>{t=clamp(t);return t*t*(3-2*t);};

  function text(ctx,value,x,y,size=33,colour=navy,options={}) {
    const {align="center",weight=700,width}=options;
    const fontWeight=Math.round(weight/100)*100;
    ctx.font=fontWeight+" "+size+"px 'Open Sans', Arial, sans-serif";
    const base=String(value);
    if (width && ctx.measureText(base).width>width) {
      size=Math.max(14,Math.floor(size*width/ctx.measureText(base).width));
      ctx.font=fontWeight+" "+size+"px 'Open Sans', Arial, sans-serif";
    }
    ctx.fillStyle=colour;
    ctx.textBaseline="middle";
    ctx.textAlign=align;
    ctx.fillText(base,x,y);
  }
  function paragraph(ctx,value,x,y,size=34,width=560,colour=navy,weight=700) {
    const fontWeight=Math.round(weight/100)*100;
    ctx.font=fontWeight+" "+size+"px 'Open Sans', Arial, sans-serif";
    const lines=[];
    for (const word of value.split(/\s+/)) {
      const last=lines.at(-1);
      if (!last || ctx.measureText(last+" "+word).width>width) lines.push(word);
      else lines[lines.length-1]=last+" "+word;
    }
    for (let i=0;i<lines.length;i++) text(ctx,lines[i],x,y+(i-(lines.length-1)/2)*size*1.36,size,colour,{weight});
  }
  function rr(ctx,x,y,w,h,r,colour,outline,width=2) {
    ctx.beginPath();
    ctx.roundRect(x,y,w,h,Math.min(r,h/2,w/2));
    if (colour) {ctx.fillStyle=colour;ctx.fill();}
    if (outline) {ctx.strokeStyle=outline;ctx.lineWidth=width;ctx.stroke();}
  }
  function disk(ctx,x,y,r,colour,outline,width=2) {
    ctx.beginPath();ctx.arc(x,y,r,0,2*Math.PI);
    ctx.fillStyle=colour;ctx.fill();
    if (outline) {ctx.strokeStyle=outline;ctx.lineWidth=width;ctx.stroke();}
  }
  function path(ctx,points,colour) {
    ctx.beginPath();
    ctx.moveTo(...points[0]);
    for (const p of points.slice(1)) ctx.lineTo(...p);
    ctx.closePath();ctx.fillStyle=colour;ctx.fill();
  }
  function polar(x,y,r,a) {return [x+r*Math.cos(a),y+r*Math.sin(a)];}
  function icon(ctx,name,x,y,r,colour=fill[shapeColour[name]],angle=0) {
    if (name==="circle") return disk(ctx,x,y,r*.78,colour);
    if (name==="star") return path(ctx,Array.from({length:10},(_,i)=>polar(x,y,r*(i%2?.46:1),i*Math.PI/5-Math.PI/2+angle)),colour);
    if (name==="triangle") return path(ctx,Array.from({length:3},(_,i)=>polar(x,y,r,i*2*Math.PI/3-Math.PI/2+angle)),colour);
    if (name==="diamond") return path(ctx,Array.from({length:4},(_,i)=>polar(x,y,r,i*Math.PI/2+angle)),colour);
    ctx.beginPath();
    if (name==="heart") {
      ctx.moveTo(x,y+r*.82);
      ctx.bezierCurveTo(x-r*1.42,y-r*.12,x-r*.62,y-r*1.24,x,y-r*.47);
      ctx.bezierCurveTo(x+r*.62,y-r*1.24,x+r*1.42,y-r*.12,x,y+r*.82);
    } else {
      ctx.moveTo(x+r*.56,y-r*.89);
      ctx.bezierCurveTo(x-r*.18,y-r*1.11,x-r*1.00,y-r*.52,x-r*.89,y+r*.13);
      ctx.bezierCurveTo(x-r*.75,y+r*.92,x+r*.23,y+r*1.10,x+r*.75,y+r*.36);
      ctx.bezierCurveTo(x-r*.09,y+r*.62,x-r*.53,y-r*.35,x+r*.56,y-r*.89);
    }
    ctx.closePath();ctx.fillStyle=colour;ctx.fill();
  }
  function arrow(ctx,dir,x,y,r,colour) {
    const a=directions[dir],c=Math.cos(a),s=Math.sin(a);
    path(ctx,[[0,-.54],[.48,-.05],[.2,-.05],[.2,.49],[-.2,.49],[-.2,-.05],[-.48,-.05]]
      .map(([u,v])=>[x+r*(u*c-v*s),y+r*(u*s+v*c)]),colour);
  }
  function line(ctx,x,y,a,b,colour,width=2) {
    ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(a,b);ctx.strokeStyle=colour;ctx.lineWidth=width;ctx.stroke();
  }
  function tileIcon(ctx,tile,x,y,size) {
    const dots=tile.dots || 0;
    const dy=dots?size*.15:0;
    if (tile.direction) arrow(ctx,tile.direction,x,y-dy,size,fill[tile.colour]);
    else icon(ctx,tile.shape,x,y-dy,size*.48,fill[tile.colour]);
    for (let i=0;i<dots;i++) disk(ctx,x+(i-(dots-1)/2)*size*.22,y+size*.49,size*.048,navy);
  }
  function palette(c) {return themes[c.theme];}
  function shell(ctx,c,logo) {
    const [background,accent,deep,light]=palette(c);
    ctx.fillStyle=background;ctx.fillRect(0,0,W,H);
    disk(ctx,688,-38,194,accent);
    disk(ctx,64,1205,211,light);
    disk(ctx,733,1130,170,accent);
    disk(ctx,678,1181,113,background);
    rr(ctx,40,41,194,84,17,white);
    if (logo && (logo.naturalWidth || logo.width)) {
      const iw=logo.naturalWidth||logo.width,ih=logo.naturalHeight||logo.height;
      const ratio=Math.min(166/iw,70/ih);
      ctx.drawImage(logo,137-iw*ratio/2,83-ih*ratio/2,iw*ratio,ih*ratio);
    } else {
      text(ctx,"MathPath",137,83,30,deep);
    }
    text(ctx,"BRAIN SMART",254,65,31,navy,{align:"left",weight:850});
    const levelLine=c.level+"   /   LESSON "+(c.lesson_number||c.lesson)+(c.worksheet_number?"   /   SHEET "+c.worksheet_number:"");
    text(ctx,levelLine,255,104,19,deep,{align:"left",weight:800,width:420});
    text(ctx,c.title,43,192,62,navy,{align:"left",width:632,weight:850});
    rr(ctx,45,258,630,77,20,white);
    rr(ctx,48,356,624,649,30,accent);
    rr(ctx,44,347,632,650,30,white);
    rr(ctx,56,359,608,626,23,light);
  }
  function timer(ctx,phase,ms,c) {
    const [,accent,deep,light]=palette(c);
    const seconds=phase.name==="done"?0:Math.max(0,Math.ceil((phase.end_ms-ms)/1000));
    const remain=String(Math.floor(seconds/60)).padStart(2,"0")+":"+String(seconds%60).padStart(2,"0");
    const tone=phase.name==="answer"?"#08775C":phase.name==="done"?"#A33060":deep;
    disk(ctx,75,289,5.5,tone);
    text(ctx,phase.label.toUpperCase(),91,288,23,tone,{align:"left",weight:850,width:405});
    text(ctx,remain,650,288,35,navy,{align:"right",weight:850});
    rr(ctx,67,314,587,7,4,light);
    const length=phase.name==="done"?0:587*clamp((phase.end_ms-ms)/(phase.end_ms-phase.start_ms));
    if (length>1) rr(ctx,67,314,length,7,4,phase.name==="answer"?"#18A581":accent);
  }
  function intro(ctx,c,t) {
    const [background,accent,deep]=palette(c);
    const x=360,y=555;
    disk(ctx,x,y,108,background);
    disk(ctx,x,y,84,white);
    for (let i=0;i<6;i++) {
      const a=i*Math.PI/3+t/2400;
      const [cx,cy]=polar(x,y,97,a);
      disk(ctx,cx,cy,6,i%2?deep:accent);
    }
    for (let i=0;i<4;i++) {
      const qx=x+(i%2-.5)*47,qy=y+(Math.floor(i/2)-.5)*47;
      rr(ctx,qx-18,qy-18,36,36,10,i===1?deep:accent);
    }
    paragraph(ctx,c.intro,360,775,35,530,navy,750);
  }
  function covered(ctx,c,t) {
    const [background,accent,deep]=palette(c);
    for (let i=0;i<15;i++) {
      const x=360+(i%5-2)*66,y=616+(Math.floor(i/5)-1)*66+5*Math.sin(i*.52+t/230);
      rr(ctx,x-28,y-28,56,56,12,i===Math.floor(t/100)%15?accent:background);
      disk(ctx,x,y,3.5,deep);
    }
    text(ctx,"Keep it in mind",360,794,37,navy,{weight:850});
  }
  function done(ctx,c,t) {
    const [background,accent,deep]=palette(c);
    disk(ctx,360,573,89,background);
    const p=ease(t/400);
    ctx.beginPath();ctx.arc(360,573,59,-Math.PI/2,-Math.PI/2+Math.PI*2*p);
    ctx.strokeStyle=deep;ctx.lineWidth=7;ctx.stroke();
    line(ctx,360,539,360,572,deep,7);
    line(ctx,360,572,388,588,deep,7);
    text(ctx,"Time’s up!",360,763,57,navy,{weight:850});
    text(ctx,"Check your result in MathPath.",360,836,27,muted,{weight:650});
  }
  function cue(ctx,c,t,paint) {
    const {cues,beatMs}=c.data;
    const index=Math.min(cues.length-1,Math.floor(t/beatMs));
    const frac=(t%beatMs)/beatMs;
    for (let i=0;i<cues.length;i++) {
      const x=360+(i-(cues.length-1)/2)*27;
      disk(ctx,x,924,i===index?6:4,i===index?palette(c)[2]:"#C8C8DD");
    }
    if (frac<.87) paint(cues[index],13*(1-ease(frac/.15)));
    else disk(ctx,360,662,7,palette(c)[1]);
  }
  function boardMetric(side,cy=669,max=491) {return {side,cy,cell:max/side};}
  function cellPosition(g,i) {
    return [360+(i%g.side-(g.side-1)/2)*g.cell,g.cy+(Math.floor(i/g.side)-(g.side-1)/2)*g.cell];
  }
  function board(ctx,g,c,contents,labels=true) {
    const [background,accent,,light]=palette(c);
    for (let i=0;i<g.side*g.side;i++) {
      const [x,y]=cellPosition(g,i);
      const size=g.cell;
      rr(ctx,x-size*.46,y-size*.46,size*.92,size*.92,12,white,accent,2);
      if (labels) text(ctx,i+1,x-size*.36,y-size*.34,Math.min(23,size*.22),muted,{align:"left",weight:800});
      const tile=contents?.[i];
      if (tile) tileIcon(ctx,tile,x,y+size*.09,size*.62);
      else if (!contents) disk(ctx,x,y,3,background);
    }
  }
  function cardGrid(ctx,c,options,paint,{y=690,offset=0,shown=4,height=170}={}) {
    const [background,accent,deep]=palette(c);
    for (let i=0;i<Math.min(shown,options.length);i++) {
      const x=360+(i%2-.5)*256,cy=y+(Math.floor(i/2)-.5)*(height+15)+offset;
      rr(ctx,x-122,cy-height/2,244,height,18,white,accent,3);
      rr(ctx,x-107,cy-height/2+14,41,35,9,background);
      text(ctx,brain.LETTERS[i],x-86.5,cy-height/2+32,19,deep,{weight:850});
      paint(options[i],x+10,cy+7);
    }
  }
  function ink(ctx,c,t) {
    const [background,accent]=palette(c);
    cue(ctx,c,t,(item,shift)=>{
      if (c.data.mode==="words") {
        rr(ctx,106,546+shift,508,224,25,white,accent,3);
        text(ctx,item.other.toUpperCase(),360,657+shift,108,brain.INKS[item.ink],{width:457,weight:900});
      } else {
        rr(ctx,195,506+shift,330,310,38,fill[item.other]);
        rr(ctx,220,531+shift,280,260,26,white);
        icon(ctx,item.shape,360,659+shift,103,fill[item.ink]);
      }
    });
  }
  function directional(ctx,c,t) {
    const [background,accent,deep]=palette(c);
    cue(ctx,c,t,(item,shift)=>{
      if (c.data.showRules) {
        rr(ctx,263,407,194,57,18,background);
        text(ctx,item.rule==="position"?"SIDE":"POINTS",360,436,24,deep,{weight:850});
      }
      rr(ctx,130,498,460,351,24,white,accent,3);
      const positions={left:[-136,0],right:[136,0],up:[0,-104],down:[0,104]};
      const choices=c.fields[0].tokens.map(token=>token.id);
      for (const name of choices) {
        const [dx,dy]=positions[name];
        disk(ctx,360+dx,674+dy,55,background);
      }
      const [dx,dy]=positions[item.position];
      arrow(ctx,item.direction,360+dx,674+dy+shift*.25,91,deep);
    });
  }
  function tracking(ctx,c,t) {
    const [,accent,deep]=palette(c),d=c.data;
    const g=boardMetric(d.side);
    board(ctx,g,c);
    const slots=[...d.initial];
    let active, progress;
    if (t>=d.cueMs) {
      const elapsed=t-d.cueMs;
      const completed=Math.min(d.steps.length,Math.floor(elapsed/d.swapMs));
      for (const {a,b} of d.steps.slice(0,completed)) {
        for (let i=0;i<slots.length;i++) if (slots[i]===a) slots[i]=b; else if (slots[i]===b) slots[i]=a;
      }
      active=d.steps[completed];
      progress=ease((elapsed%d.swapMs)/d.swapMs);
    }
    for (const [i,slot] of slots.entries()) {
      let [x,y]=cellPosition(g,slot);
      if (active && (slot===active.a || slot===active.b)) {
        const [tx,ty]=cellPosition(g,slot===active.a?active.b:active.a);
        const arc=Math.sin(Math.PI*progress)*.28;
        const dx=tx-x,dy=ty-y;
        x+=dx*progress-dy*arc;y+=dy*progress+dx*arc;
      }
      const target=i===0&&t<d.cueMs;
      const radius=g.cell*.21;
      disk(ctx,x+2,y+5,radius,accent);
      disk(ctx,x,y,radius,target?fill.pink:fill.blue,white,3);
      if (target) icon(ctx,"star",x,y,radius*.64,white);
    }
  }
  function pattern(ctx,c,t) {
    const [background,accent]=palette(c);
    cue(ctx,c,t,(item,shift)=>{
      rr(ctx,209,517+shift,302,295,35,white,accent,3);
      tileIcon(ctx,item,360,654+shift,179);
    });
  }
  function rules(ctx,c,shown) {
    const [background,accent,deep]=palette(c),d=c.data;
    text(ctx,d.ruleText,360,485,27,deep,{width:540,weight:850});
    for (const [i,cond] of d.conditions.entries()) {
      const x=360+(i-(d.conditions.length-1)/2)*144;
      rr(ctx,x-58,512,116,65,14,background);
      if (cond.kind==="shape") icon(ctx,cond.value,x,544,24,deep);
      if (cond.kind==="colour") disk(ctx,x,544,20,fill[cond.value]);
      if (cond.kind==="dots") for (let j=0;j<cond.value;j++) disk(ctx,x+(j-(cond.value-1)/2)*22,544,5,deep);
    }
    cardGrid(ctx,c,d.options,(card,x,y)=>tileIcon(ctx,{...card,dots:d.showDots?card.dots:0},x,y,86),{y:767,height:155,shown});
  }
  function matrix(ctx,side,tiles,x,y,cell,c) {
    const [background,accent]=palette(c);
    const occupied=new Map(tiles.map(tile=>[tile.cell,tile.colour]));
    for (let r=0;r<side;r++) for (let k=0;k<side;k++) {
      const cx=x+(k-(side-1)/2)*cell,cy=y+(r-(side-1)/2)*cell;
      const colour=occupied.get(r*side+k);
      rr(ctx,cx-cell*.437,cy-cell*.437,cell*.874,cell*.874,cell*.14,colour?fill[colour]:white,colour?null:accent,2);
    }
  }
  function finishClues(ctx,c,t) {
    const [background,accent,deep]=palette(c),clues=c.data.clues;
    for (const [i,[earlier,later]] of clues.entries()) {
      const y=671+(i-(clues.length-1)/2)*95;
      const fraction=ease((t-i*260)/380);
      if (fraction===0) continue;
      ctx.save();ctx.globalAlpha=fraction;
      rr(ctx,154+12*(1-fraction),y-38,412,76,15,white,accent,2);
      icon(ctx,earlier,235,y,29);
      arrow(ctx,"right",360,y,48,deep);
      icon(ctx,later,485,y,29);
      ctx.restore();
    }
  }
  function maze(ctx,c,hidden) {
    const [background,accent,deep]=palette(c),d=c.data;
    const g=boardMetric(d.size,666,484);
    for (let i=0;i<d.tiles.length;i++) {
      const [x,y]=cellPosition(g,i),size=g.cell*.91;
      const start=!hidden&&i===0;
      rr(ctx,x-size/2,y-size/2,size,size,11,start?background:white,start?deep:accent,start?4:2);
      if (!hidden) {
        if (d.symbols) icon(ctx,d.valid[i]?"star":"moon",x,y,size*.34,d.valid[i]?fill.gold:fill.purple);
        else text(ctx,d.tiles[i],x,y,Math.min(39,size*.48),navy,{weight:850});
      }
    }
    if (!hidden) text(ctx,"START",cellPosition(g,0)[0],402,17,deep,{weight:850});
    for (const [i,col] of d.exits.entries()) {
      const [x]=cellPosition(g,col);
      rr(ctx,x-27,928,54,42,10,background);
      text(ctx,brain.LETTERS[i],x,950,22,deep,{weight:850});
    }
  }
  function numberCard(ctx,c,value,shift=0) {
    const [,accent,deep]=palette(c);
    rr(ctx,99,543+shift,522,225,25,white,accent,3);
    text(ctx,value,360,654+shift,94,deep,{width:476,weight:900});
  }
  function spot(ctx,c,t) {
    const d=c.data;
    const g=boardMetric(d.side);
    if (t>=d.viewMs && t<d.viewMs+d.gapMs) {
      board(ctx,g,c);
      text(ctx,"NEXT PICTURE",360,403,20,muted,{weight:850});
    } else {
      const before=t<d.viewMs;
      board(ctx,g,c,before?d.first:d.second);
      text(ctx,before?"FIRST PICTURE":"SECOND PICTURE",360,403,20,palette(c)[2],{weight:850});
    }
  }
  function moveBoard(ctx,c,tiles,x,y,label) {
    const [background,accent,deep]=palette(c),{rows,cols}=c.data;
    const cell=rows===2?72:68;
    const at=new Map(tiles.map(tile=>[tile.cell,tile]));
    text(ctx,label,x,y-rows*cell/2-31,20,deep,{weight:850});
    for (let i=0;i<rows*cols;i++) {
      const cx=x+(i%cols-(cols-1)/2)*cell,cy=y+(Math.floor(i/cols)-(rows-1)/2)*cell;
      rr(ctx,cx-cell*.45,cy-cell*.45,cell*.9,cell*.9,9,white,accent,2);
      text(ctx,i+1,cx-cell*.34,cy-cell*.32,13,muted,{align:"left",weight:850});
      const tile=at.get(i);
      if (tile) icon(ctx,tile.shape,cx,cy+4,20,fill[tile.colour]);
    }
  }
  function stickDigits(ctx,value,y,maxWidth) {
    const glyphs=value.replaceAll(" ","").split("");
    const step=Math.min(86,maxWidth/glyphs.length);
    const bars=[
      [-.28,-.54,.28,-.54],[.30,-.49,.30,-.04],[.30,.04,.30,.49],
      [-.28,.54,.28,.54],[-.30,.04,-.30,.49],[-.30,-.49,-.30,-.04],[-.28,0,.28,0],
    ];
    ctx.save();
    ctx.lineCap="round";
    for (const [i,glyph] of glyphs.entries()) {
      const x=360+(i-(glyphs.length-1)/2)*step;
      if (glyph==="+"||glyph==="−"||glyph==="=") {
        text(ctx,glyph,x,y,step*.71,"#5B3611",{weight:850});
        continue;
      }
      const mask=brain.SEGMENTS[Number(glyph)];
      for (const [j,[a,b,c,d]] of bars.entries()) {
        if (mask&(1<<j)) line(ctx,x+step*a,y+step*b,x+step*c,y+step*d,"#A85D14",step*.105);
      }
    }
    ctx.restore();
  }
  function oneMove(ctx,c,answering) {
    const [background,accent,deep]=palette(c),d=c.data;
    const y=answering?(d.mode==="tiles"?582:550):652;
    if (d.mode==="tiles") {
      moveBoard(ctx,c,d.original,213,y,"START");
      moveBoard(ctx,c,d.goal,507,y,"GOAL");
      arrow(ctx,"right",360,y,50,deep);
    } else {
      rr(ctx,90,y-88,540,176,24,white,accent,3);
      stickDigits(ctx,d.source,y,505);
    }
    if (answering) cardGrid(ctx,c,d.labels,(label,x,y)=>text(ctx,label.replace(" → "," to "),x,y+10,29,deep,{width:196,weight:850}),
      {y:827,height:106});
  }
  function watch(ctx,c,t) {
    switch (c.kind) {
      case "ink-colour": ink(ctx,c,t); break;
      case "arrow-switch": directional(ctx,c,t); break;
      case "track-target": tracking(ctx,c,t); break;
      case "picture-memory": {
        const cards=Object.fromEntries(c.data.cards.map(tile=>[tile.cell,tile]));
        board(ctx,boardMetric(c.data.side),c,cards);
        break;
      }
      case "pattern-predictor": pattern(ctx,c,t); break;
      case "rule-detective": rules(ctx,c,Math.min(4,1+Math.floor(t/360))); break;
      case "mirror-turn": matrix(ctx,c.data.side,c.data.base,360,666,Math.min(119,475/c.data.side),c); break;
      case "finish-line-logic": finishClues(ctx,c,t); break;
      case "pathfinder": maze(ctx,c,false); break;
      case "flash-maths": cue(ctx,c,t,(value,shift)=>numberCard(ctx,c,value,shift)); break;
      case "spot-the-change": spot(ctx,c,t); break;
      case "one-move": oneMove(ctx,c,false); break;
      case "double-challenge": cue(ctx,c,t,(value,shift)=>{
        const [background,accent]=palette(c);
        disk(ctx,360,658+shift,128,background);
        disk(ctx,360,658+shift,106,white,accent,3);
        icon(ctx,value,360,658+shift,76);
      }); break;
    }
  }
  function solve(ctx,c) {
    if (c.data.dots) {
      const [,accent,deep]=palette(c);
      rr(ctx,133,535,454,239,24,white,accent,3);
      for (let i=0;i<c.data.dots;i++) {
        disk(ctx,360+(i-(c.data.dots-1)/2)*76,650,24,deep);
      }
      text(ctx,"How many dots?",360,823,31,navy,{weight:800});
    } else numberCard(ctx,c,c.data.problem);
  }
  function slots(ctx,c,count,y) {
    const [background,accent,deep]=palette(c);
    for (let i=0;i<count;i++) {
      const x=360+(i-(count-1)/2)*74;
      rr(ctx,x-30,y-34,60,68,13,background,accent,2);
      text(ctx,i+1,x,y,23,deep,{weight:850});
    }
  }
  function blank(ctx,c) {
    const [background,accent,deep]=palette(c);
    rr(ctx,239,552,242,224,30,background,accent,3);
    text(ctx,"?",360,666,105,deep,{weight:850});
  }
  function answer(ctx,c) {
    const [background,accent,deep]=palette(c),d=c.data;
    text(ctx,c.question,360,413,36,navy,{width:572,weight:850});
    switch (c.kind) {
      case "ink-colour":
      case "arrow-switch":
        slots(ctx,c,d.cues.length,646);
        for (const [i,token] of c.fields[0].tokens.entries()) {
          const x=360+(i-(c.fields[0].tokens.length-1)/2)*84;
          if (c.kind==="ink-colour") disk(ctx,x,793,21,c.data.mode==="words"?brain.INKS[token.id]:fill[token.id]);
          else arrow(ctx,token.id,x,793,42,deep);
          text(ctx,token.label,x,846,17,muted,{weight:750});
        }
        break;
      case "track-target":
      case "spot-the-change":
        board(ctx,boardMetric(d.side,677),c);
        break;
      case "picture-memory": {
        const g=boardMetric(d.side,725,434);
        for (const [i,q] of d.queries.entries()) {
          const x=360+(i-(d.queries.length-1)/2)*115;
          if (d.queries.length>1) text(ctx,i+1,x-34,478,18,muted);
          icon(ctx,q.shape,x,478,27,fill[q.colour]);
        }
        board(ctx,g,c);
        break;
      }
      case "pattern-predictor":
        cardGrid(ctx,c,d.options,(tile,x,y)=>tileIcon(ctx,tile,x,y,104),{y:695});
        break;
      case "rule-detective": rules(ctx,c,4); break;
      case "mirror-turn":
        paragraph(ctx,d.operationLabel,360,482,24,525,deep,800);
        cardGrid(ctx,c,d.options,(tiles,x,y)=>matrix(ctx,d.side,tiles,x,y,122/d.side,c),{y:719,height:174});
        break;
      case "finish-line-logic":
        if (d.chain) slots(ctx,c,c.fields[0].length,672);
        else cardGrid(ctx,c,d.options,(shape,x,y)=>icon(ctx,shape,x,y,52),{y:695});
        break;
      case "pathfinder": maze(ctx,c,true); break;
      case "flash-maths": blank(ctx,c); break;
      case "one-move": oneMove(ctx,c,true); break;
      case "double-challenge":
        text(ctx,d.dots?"DOT COUNT":"CALCULATION TOTAL",360,527,20,muted,{weight:850});
        rr(ctx,273,560,174,80,17,background,accent,2);
        text(ctx,"?",360,600,47,deep,{weight:850});
        paragraph(ctx,d.rule,360,730,25,550,muted,750);
        slots(ctx,c,d.cues.length,826);
        break;
    }
  }
  function phaseAt(c,ms) {
    return c.phases.find(p=>ms>=p.start_ms&&ms<p.end_ms)||c.phases.at(-1);
  }
  function render(ctx,c,ms,logo) {
    ctx.setTransform(ctx.canvas.width/W,0,0,ctx.canvas.height/H,0,0);
    ctx.globalAlpha=1;
    shell(ctx,c,logo);
    const phase=phaseAt(c,ms),t=clamp(ms-phase.start_ms,0,phase.end_ms-phase.start_ms);
    timer(ctx,phase,ms,c);
    switch (phase.name) {
      case "ready": intro(ctx,c,t);break;
      case "watch":
        watch(ctx,c,t);
        paragraph(ctx,c.watchHint,360,1080,29,594,navy);
        break;
      case "mask": covered(ctx,c,t);break;
      case "solve":
        solve(ctx,c);
        paragraph(ctx,c.data.rule,360,1078,28,582,navy);
        break;
      case "answer":
        answer(ctx,c);
        text(ctx,"Enter your answer in MathPath.",360,1080,28,palette(c)[2],{weight:800});
        break;
      case "done": done(ctx,c,t);break;
    }
    return phase;
  }
  return {W,H,render,phaseAt,fill,shapeColour,shell,timer,intro,covered,done,text,rr,disk,icon,arrow,tileIcon,palette,ease,line};
});
