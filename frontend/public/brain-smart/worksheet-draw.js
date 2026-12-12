(function(root,factory){
  const common=typeof module==="object"&&module.exports;
  const api=factory(common?require("./draw.js"):root.BrainSmartDraw,common?require("./challenges.js"):root.BrainSmart);
  if(common)module.exports=api;
  else root.WorksheetDraw=api;
})(globalThis,function(base,classic){
  "use strict";
  const {W,H,phaseAt,text,rr,disk,icon,arrow,palette,fill,ease,line}=base;
  const navy="#1D2544",white="#FFFFFF",muted="#505776";
  const full={x:76,y:454,w:568,h:465};
  const compact={x:84,y:454,w:552,h:212};
  const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));

  function wrap(ctx,value,x,y,maxW,maxH,desired=31,colour=navy,weight=750,maxLines=4){
    let size=desired,rows;
    const fw=Math.round(weight/100)*100;
    const words=String(value).split(/\s+/);
    do{
      ctx.font=fw+" "+size+"px 'Open Sans', Arial, sans-serif";
      rows=[];
      for(const word of words){
        const last=rows.at(-1);
        if(!last||ctx.measureText(last+" "+word).width>maxW)rows.push(word);
        else rows[rows.length-1]=last+" "+word;
      }
      if(rows.length<=maxLines&&rows.length*size*1.22<=maxH&&rows.every(v=>ctx.measureText(v).width<=maxW))break;
      size-=1;
    }while(size>14);
    for(let i=0;i<rows.length;i++)text(ctx,rows[i],x,y+(i-(rows.length-1)/2)*size*1.22,size,colour,{width:maxW,weight:fw});
  }
  function emoji(ctx,value,x,y,size){
    ctx.font=size+"px 'Noto Color Emoji','Apple Color Emoji','Segoe UI Emoji',sans-serif";
    ctx.textAlign="center";
    ctx.textBaseline="middle";
    ctx.fillStyle=navy;
    ctx.fillText(value,x,y);
  }
  function asItem(value){return typeof value==="object"?value:{name:String(value)};}
  function picture(ctx,item,x,y,size,colour){
    if(item.emoji)emoji(ctx,item.emoji,x,y,size);
    if(item.shape){
      icon(ctx,item.shape,x,y,size*.53,fill[item.colour]||colour);
      if(item.dot)disk(ctx,x,y,size*.11,navy,white,2);
    }
    if(item.direction)arrow(ctx,item.direction,x,y,size,fill[item.colour]||colour);
  }
  function hasArt(item){return item.emoji||item.shape||item.direction;}
  function lineLabel(ctx,value,x,y,w,colour){
    text(ctx,value,x,y,19,colour,{weight:800,width:w});
  }
  function caption(ctx,c,value,x,y,w){
    if(value)lineLabel(ctx,value.toUpperCase(),x,y,w,palette(c)[2]);
  }
  function centredRect(b,cx=360){
    return {...b,x:cx-b.w/2};
  }
  function cardDeck(ctx,c,scene,b){
    const [bg,accent,deep]=palette(c);
    const list=scene.items.map(asItem);
    const col=scene.cols||Math.min(4,list.length);
    const row=Math.ceil(list.length/col);
    const cap=scene.caption?30:0;
    caption(ctx,c,scene.caption,b.x+b.w/2,b.y+15,b.w);
    const itemWidth=Math.min(col===1?248:180,(b.w-(col-1)*8)/col);
    const itemHeight=Math.min(row===1?185:151,(b.h-cap-(row-1)*8)/row);
    const midY=b.y+cap+(b.h-cap)/2;
    for(const [i,item] of list.entries()){
      const r=Math.floor(i/col),j=i%col;
      const rowLength=Math.min(col,list.length-r*col);
      const x=b.x+b.w/2+(j-(rowLength-1)/2)*(itemWidth+8);
      const y=midY+(r-(row-1)/2)*(itemHeight+8);
      rr(ctx,x-itemWidth/2,y-itemHeight/2,itemWidth,itemHeight,15,white,accent,2);
      if(scene.numbered)text(ctx,i+1,x-itemWidth/2+12,y-itemHeight/2+13,16,muted,{weight:800,align:"left"});
      if(hasArt(item)){
        picture(ctx,item,x,y-(item.name?9:0),Math.min(itemHeight*.48,itemWidth*.59,90),deep);
        if(item.name)text(ctx,item.name,x,y+itemHeight*.33,17,navy,{weight:750,width:itemWidth-12});
      }else if(item.name)wrap(ctx,item.name,x,y,itemWidth-16,itemHeight-14,23,navy,750,3);
      else disk(ctx,x,y,3.5,bg);
    }
  }
  function fires(ctx,item,x,y){
    const glowing=item.signal==="GLOW";
    const colour=glowing?"#E9A919":"#8E74AC";
    if(glowing){
      disk(ctx,x,y+18,89,"#FFF0AC");disk(ctx,x,y+18,62,"#FEE475");disk(ctx,x,y+18,38,"#F5BE2B");
    }
    disk(ctx,x-31,y-9,29,glowing?"#D3ECE5":"#DDD1EB");
    disk(ctx,x+31,y-9,29,glowing?"#D3ECE5":"#DDD1EB");
    disk(ctx,x,y-23,21,"#463652");
    disk(ctx,x,y+18,23,colour,navy,3);
    disk(ctx,x-7,y-26,3,white);disk(ctx,x+7,y-26,3,white);
  }
  function stream(ctx,c,s,t,b){
    const [bg,accent,deep]=palette(c);
    const lead=s.lead&&t<s.leadMs;
    const elapsed=lead?0:Math.max(0,t-(s.leadMs||0));
    const index=Math.min(s.items.length-1,Math.floor(elapsed/s.beat));
    const piece=asItem(lead?s.lead:s.items[index]);
    const fraction=lead?0:(elapsed%s.beat)/s.beat;
    const x=b.x+b.w/2,y=b.y+b.h/2-6;
    for(let i=0;i<s.items.length;i++)disk(ctx,x+(i-(s.items.length-1)/2)*24,b.y+b.h-7,i===index?5.5:3.8,i===index?deep:accent);
    if(fraction>.87){disk(ctx,x,y,7,accent);return;}
    const w=Math.min(490,b.w-36),h=Math.min(306,b.h-48);
    const rise=16*(1-ease(fraction/.15));
    rr(ctx,x-w/2,y-h/2+rise,w,h,26,white,accent,3);
    if(piece.signal){
      const clr=fill[piece.colour]||deep;
      const back=piece.colour==="green"?"#D9F6EB":piece.colour==="red"?"#FFE3EA":bg;
      rr(ctx,x-122,y-h/2+18+rise,244,53,18,back);
      disk(ctx,x-103,y-h/2+45+rise,8,clr);
      text(ctx,piece.signal,x+4,y-h/2+45+rise,22,navy,{weight:850,width:190});
    }
    if(s.art==="fireflies"){fires(ctx,piece,x,y+27+rise);return;}
    if(hasArt(piece)){
      picture(ctx,piece,x,y+(piece.signal?20:0)+rise,132,deep);
      if(piece.name&&piece.name!=="Start")text(ctx,piece.name,x,y+99+rise,26,navy,{width:w-25,weight:800});
    }else{
      wrap(ctx,piece.name,x,y+(piece.signal?26:0)+rise,w-38,h-75,piece.ink?82:67,piece.ink?classic.INKS[piece.ink]:deep,850,3);
    }
  }
  function clues(ctx,c,scene,t,b,watch){
    const [bg,accent,deep]=palette(c);
    const values=scene.lines.map(asItem);
    const shown=watch&&scene.reveal?Math.min(values.length,1+Math.floor(t/920)):values.length;
    const h=Math.min(115,(b.h-(values.length-1)*9)/values.length);
    const cy=b.y+b.h/2;
    for(let i=0;i<shown;i++){
      const item=values[i];
      const y=cy+(i-(values.length-1)/2)*(h+9);
      const w=b.w-18;
      const isArt=hasArt(item);
      const x=b.x+b.w/2;
      rr(ctx,x-w/2,y-h/2,w,h,14,item.colour?bg:white,accent,2);
      if(isArt)picture(ctx,item,x-w/2+38,y,Math.min(53,h*.72),deep);
      wrap(ctx,item.name,x+(isArt?26:0),y,w-(isArt?106:24),h-8,h<67?25:33,navy,750,3);
    }
  }
  function pairs(ctx,c,scene,b){
    const [bg,accent,deep]=palette(c);
    const h=Math.min(90,(b.h-(scene.pairs.length-1)*11)/scene.pairs.length);
    for(let i=0;i<scene.pairs.length;i++){
      const {left,right}=scene.pairs[i];
      const x=b.x+b.w/2,y=b.y+b.h/2+(i-(scene.pairs.length-1)/2)*(h+11);
      rr(ctx,x-194,y-h/2,388,h,16,white,accent,3);
      const paint=(item,xx)=>hasArt(item)?picture(ctx,item,xx,y,Math.min(64,h*.65),deep):text(ctx,item.name,xx,y,37,navy,{weight:850});
      paint(left,x-102);
      arrow(ctx,"right",x,y,42,deep);
      paint(right,x+103);
    }
  }
  function bridge(ctx,c,scene,b){
    const [bg,accent,deep]=palette(c);
    const step=Math.min(82,(b.w-45)/scene.span),height=Math.min(79,b.h*.35);
    const y=b.y+b.h/2,x=b.x+b.w/2;
    line(ctx,x-scene.span*step/2-17,y+height*.68,x+scene.span*step/2+17,y+height*.68,accent,12);
    for(let i=0;i<scene.span;i++){
      const cx=x+(i-(scene.span-1)/2)*step;
      rr(ctx,cx-step*.45,y-height/2,step*.9,height,10,i<scene.used?fill.blue:white,i<scene.used?deep:accent,3);
      if(i>=scene.used)disk(ctx,cx,y,4,accent);
    }
  }
  function matrix(ctx,c,scene,b){
    const [bg,accent,deep]=palette(c);
    const side=scene.size,step=Math.min(94,(b.h-14)/side,(b.w-20)/side);
    const cx=b.x+b.w/2,cy=b.y+b.h/2;
    for(let i=0;i<side*side;i++){
      const x=cx+(i%side-(side-1)/2)*step,y=cy+(Math.floor(i/side)-(side-1)/2)*step;
      const fold=scene.type==="fold";
      const mark=fold?i===scene.punch:scene.hole.includes(i);
      rr(ctx,x-step*.45,y-step*.45,step*.9,step*.9,Math.min(10,step*.15),fold?white:mark?white:fill.blue,accent,2);
      if(fold){
        text(ctx,i+1,x,y,Math.min(28,step*.42),mark?white:navy,{weight:800});
        if(mark){disk(ctx,x,y,step*.32,fill.pink,white,2);text(ctx,i+1,x,y,Math.min(28,step*.40),white,{weight:850});}
      }
    }
    if(scene.type==="fold"){
      for(let y=cy-side*step/2;y<cy+side*step/2;y+=13)line(ctx,cx,y,cx,y+7,deep,3);
    }
  }
  function scale(ctx,c,scene,b){
    const [bg,accent,deep]=palette(c);
    const x=b.x+b.w/2,y=b.y+b.h/2+6;
    const panY=y+Math.min(53,b.h*.21);
    const offset=Math.min(141,b.w*.24);
    const size=Math.min(34,b.w/19,b.h*.19);
    line(ctx,x,y-30,x,panY+40,deep,8);
    line(ctx,x-offset,y-30,x+offset,y-30,deep,7);
    for(const side of [-1,1]){
      const px=x+side*offset;
      line(ctx,px,y-30,px,panY,deep,3);
      rr(ctx,px-107,panY,214,15,7,accent);
    }
    rr(ctx,x-48,panY+35,96,14,7,deep);
    for(let i=0;i<scene.unit;i++){
      const px=x-offset-48+(i-(scene.unit-1)/2)*size;
      rr(ctx,px-size*.42,panY-size-3,size*.84,size,6,fill.blue,deep,2);
    }
    rr(ctx,x-offset+20,panY-size-6,73,size+3,7,bg,accent,2);
    text(ctx,scene.brick+" kg",x-offset+56,panY-size/2-5,17,navy,{weight:850});
    rr(ctx,x+offset-48,panY-size-10,96,size+7,8,bg,accent,2);
    text(ctx,scene.total+" kg",x+offset,panY-size/2-7,21,navy,{weight:850});
  }
  function table(ctx,c,scene,b){
    const [bg,accent,deep]=palette(c);
    const rows=[scene.head,...scene.rows];
    const h=Math.min(68,(b.h-10)/rows.length);
    const width=b.w-22,col=width/scene.head.length;
    const y0=b.y+b.h/2-rows.length*h/2;
    for(let i=0;i<rows.length;i++){
      const y=y0+i*h;
      rr(ctx,b.x+11,y,width,h-4,10,i===0?accent:white,i===0?null:bg,2);
      for(const [j,value] of rows[i].entries()){
        text(ctx,value,b.x+11+(j+.5)*col,y+(h-4)/2,Math.min(i===0?24:29,h*.61),i===0?deep:navy,{weight:850,width:col-14});
      }
    }
  }
  function network(ctx,c,scene,b){
    const [bg,accent,deep]=palette(c);
    const xy={
      S:[.07,.50],A:[.32,.15],B:[.32,.85],C:[.65,.50],F:[.93,.50],
    };
    const p=key=>[b.x+xy[key][0]*b.w,b.y+xy[key][1]*b.h];
    for(const [a,z] of scene.edges){
      const [x,y]=p(a),[u,v]=p(z);
      line(ctx,x,y,u,v,accent,6);
    }
    for(const [a,z,cost] of scene.edges){
      const [x,y]=p(a),[u,v]=p(z);
      const f=z==="F"&&a!=="C"?.64:.5;
      const cx=x+(u-x)*f,cy=y+(v-y)*f+(a==="A"&&z==="F"?-10:a==="B"&&z==="F"?10:0);
      rr(ctx,cx-18,cy-14,36,28,8,white,accent,2);
      text(ctx,cost,cx,cy,16,deep,{weight:850});
    }
    for(const k of Object.keys(xy)){
      const [x,y]=p(k);
      disk(ctx,x,y,24,k==="S"||k==="F"?deep:white,deep,3);
      text(ctx,k,x,y,20,k==="S"||k==="F"?white:deep,{weight:850});
    }
  }
  // The A-Z and science quiz (schema 4): the starting letter as a big tile
  // (only when the question shows it), the question's picture, the topic.
  function letterTile(ctx,c,value,x,y,size){
    const [bg,accent,deep]=palette(c);
    rr(ctx,x-size/2+6,y-size/2+8,size,size,size*.2,accent);
    rr(ctx,x-size/2,y-size/2,size,size,size*.2,deep,deep,3);
    rr(ctx,x-size/2+10,y-size/2+10,size-20,size-20,size*.16,null,white,2);
    text(ctx,value,x,y+size*.03,size*.62,white,{weight:850});
  }
  function quizCard(ctx,c,s,b){
    const [bg,accent,deep]=palette(c);
    const cap=s.caption?32:0;
    if(s.caption)caption(ctx,c,s.caption,b.x+b.w/2,b.y+15,b.w);
    const top=b.y+cap,h=b.h-cap,cy=top+h/2;
    const size=Math.min(h-22,b.w*.4,250);
    const parts=[s.letter?"letter":null,s.picture?"picture":null].filter(Boolean);
    if(!parts.length){
      rr(ctx,b.x+b.w/2-size/2,cy-size/2,size,size,size*.2,bg,accent,3);
      emoji(ctx,c.quiz&&c.quiz.kind==="science"?"🔬":"💡",b.x+b.w/2,cy,size*.48);
      return;
    }
    const gap=Math.min(46,b.w*.08);
    const total=parts.length*size+(parts.length-1)*gap;
    parts.forEach((part,i)=>{
      const x=b.x+b.w/2-total/2+size/2+i*(size+gap);
      if(part==="letter")letterTile(ctx,c,s.letter,x,cy,size);
      else{
        rr(ctx,x-size/2,cy-size/2,size,size,size*.2,white,accent,3);
        emoji(ctx,s.picture.emoji,x,cy,size*.56);
      }
    });
  }
  function paintScene(ctx,c,s,b,t,watch){
    if(!s)return;
    switch(s.type){
      case "cards":cardDeck(ctx,c,s,b);break;
      case "flash":stream(ctx,c,s,t,b);break;
      case "snapshots":{
        const second=t>=s.view+s.gap,between=t>=s.view&&!second;
        if(between){
          caption(ctx,c,"Get ready for the next view",b.x+b.w/2,b.y+b.h/2,b.w);
        }else cardDeck(ctx,c,{...s,items:second?s.second:s.first,caption:second?s.after:s.before},b);
        break;
      }
      case "panels":clues(ctx,c,s,t,b,watch);break;
      case "pairs":pairs(ctx,c,s,b);break;
      case "bridge":bridge(ctx,c,s,b);break;
      case "shape-board":case "fold":matrix(ctx,c,s,b);break;
      case "balance":scale(ctx,c,s,b);break;
      case "table":table(ctx,c,s,b);break;
      case "network":network(ctx,c,s,b);break;
      case "letter":quizCard(ctx,c,s,b);break;
    }
  }
  function optionArt(ctx,c,o,x,y){
    const [,accent,deep]=palette(c);
    if(o.units){
      for(let i=0;i<o.units;i++){
        const cx=x+(i-(o.units-1)/2)*24;
        rr(ctx,cx-10,y-10,20,20,5,fill.blue,accent,2);
      }
    }else if(o.bitmap){
      const r=Math.max(...o.bitmap.map(a=>a[0])),col=Math.max(...o.bitmap.map(a=>a[1]));
      for(const [a,b] of o.bitmap)rr(ctx,x+(b-col/2)*23-10,y+(a-r/2)*23-10,20,20,4,fill.blue,deep,1);
    }else picture(ctx,o,x,y,56,deep);
  }
  function choices(ctx,c){
    const [bg,accent,deep]=palette(c);
    const keep=c.keep||c.answerScene;
    const center=keep?825:691;
    const height=keep?133:177;
    for(const [i,item] of c.options.map(asItem).entries()){
      const x=360+(i%2-.5)*257,y=center+(Math.floor(i/2)-.5)*(height+13);
      rr(ctx,x-122,y-height/2,244,height,15,white,accent,3);
      rr(ctx,x-108,y-height/2+13,35,31,9,bg);
      text(ctx,classic.LETTERS[i],x-90.5,y-height/2+28,16,deep,{weight:850});
      if(hasArt(item)||item.units||item.bitmap){
        optionArt(ctx,c,item,x+7,y-9);
        wrap(ctx,item.name,x,y+height*.32,212,38,21,navy,750,2);
      }else wrap(ctx,item.name,x+7,y+8,201,height-40,keep?27:31,navy,780,4);
    }
  }
  function responseSlots(ctx,c,y){
    const [bg,accent,deep]=palette(c);
    const field=c.fields[0];
    if(field.type==="integer"){
      rr(ctx,247,y-66,226,132,25,bg,accent,3);
      text(ctx,"?",360,y,71,deep,{weight:850});
    }else if(field.type==="short_text"){
      // A typing box with one plain writing line: no dashes, so nothing hints
      // at the length, and no letter in front, so the whole word is typed
      // (the letter tile above already shows the starting letter).
      rr(ctx,100,y-58,520,116,24,white,accent,3);
      line(ctx,148,y+26,572,y+26,accent,5);
    }else{
      const size=Math.min(62,520/field.length-8);
      for(let i=0;i<field.length;i++){
        const x=360+(i-(field.length-1)/2)*(size+8);
        rr(ctx,x-size/2,y-32,size,64,10,bg,accent,2);
        text(ctx,i+1,x,y,21,deep,{weight:850});
      }
    }
  }
  function answer(ctx,c){
    const [,,deep]=palette(c);
    wrap(ctx,c.question,360,411,571,79,35,navy,850,2);
    const picture=c.answerScene||(c.keep?c.scene:null);
    if(c.options){
      if(picture)paintScene(ctx,c,picture,compact,0,false);
      choices(ctx,c);
    }else if(picture){
      paintScene(ctx,c,picture,{...full,y:471,h:280},0,false);
      responseSlots(ctx,c,839);
    }else responseSlots(ctx,c,661);
    wrap(ctx,c.scene.answerHint||"Enter your answer in MathPath.",360,1078,585,91,28,deep,800,3);
  }
  function render(ctx,c,ms,logo){
    if(c.kind!=="worksheet-scene")return base.render(ctx,c,ms,logo);
    ctx.setTransform(ctx.canvas.width/W,0,0,ctx.canvas.height/H,0,0);
    ctx.globalAlpha=1;
    base.shell(ctx,c,logo);
    const phase=phaseAt(c,ms),t=clamp(ms-phase.start_ms,0,phase.end_ms-phase.start_ms);
    base.timer(ctx,phase,ms,c);
    if(phase.name==="ready")base.intro(ctx,c,t);
    else if(phase.name==="watch"){
      if(c.keep)wrap(ctx,c.question,360,404,566,74,29,navy,800,2);
      paintScene(ctx,c,c.scene,full,t,true);
      wrap(ctx,c.watchHint,360,1078,592,94,27,navy,750,3);
    }else if(phase.name==="mask")base.covered(ctx,c,t);
    else if(phase.name==="answer")answer(ctx,c);
    else base.done(ctx,c,t);
    return phase;
  }
  function animates(c,phase){
    if(c.kind!=="worksheet-scene")return true;
    if(phase.name!=="watch")return false;
    return ["flash","snapshots"].includes(c.scene.type)||c.scene.reveal;
  }
  return {...base,render,animates};
});
