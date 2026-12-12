(function(root,factory){
  const node=typeof module==="object"&&module.exports;
  const api=factory(
    node?require("./challenges.js"):root.BrainSmart,
    node?require("./knowledge.js"):root.BrainSmartKnowledge,
    node?require("./quiz-bank.js"):root.BrainSmartQuiz,
  );
  if(node)module.exports=api;
  else root.WorksheetBank=api;
})(globalThis,function(classic,knowledge,quiz){
  "use strict";
  // Schema 4 (pack bs4-2026-12-11): A-Z quiz in the knowledge slot, science
  // sets and the practice library, short-text answers, the Bloomers profile
  // and read-aloud text. Activities that existed in schema 3 keep their IDs
  // (prefix "bs3"), scenes, options, keys and timings exactly.
  const VERSION=4;
  const PACK_VERSION="bs4-2026-12-11";
  const ID_PREFIX="bs3";
  const {SHAPES,COLOURS,DIRECTIONS,LETTERS}=classic;
  // Bloomers (YLM-L0, under 8): YLP's difficulty (index 0) with smaller
  // counts, picture formats only and longer watch and answer windows. Kept
  // apart from the shared level list so no other level's index moves.
  const bloomers={code:"BLM",name:"Bloomers",index:0,cues:2,cueMs:2000,trackSide:2,pieces:3,swaps:1,swapMs:1600,
    pictures:2,grid:2,spatialSide:2,spatialTiles:3,racers:3,mazeSide:3,mathCards:2,memoryLength:2,colourCount:3,young:true};
  const YOUNG_STRETCH=1.35;
  const levels=[...classic.levels,bloomers];
  const ALPHABET="ABCDEFGHIJKLMNOPQRSTUVWXYZ".split("");
  const READ_ALOUD=new Set(["BLM","YLP","PL-1"]);
  const bank=quiz||{az:[],science:[]};
  const range=n=>Array.from({length:n},(_,i)=>i);
  const title=s=>String(s).charAt(0).toUpperCase()+String(s).slice(1);
  const quantise=ms=>Math.round(ms/50)*50;
  const label=v=>typeof v==="object"?v.name:String(v);
  const picture=(name,emoji)=>({name,emoji});
  const shape=(name,colour)=>({name:title(name),shape:name,colour});
  const toys=[
    picture("Kite","🪁"),picture("Drum","🥁"),picture("Teddy","🧸"),picture("Ball","⚽"),
    picture("Train","🚂"),picture("Robot","🤖"),picture("Balloon","🎈"),picture("Boat","⛵"),
  ];
  const school=[
    picture("Book","📘"),picture("Pencil","✏️"),picture("Ruler","📏"),picture("Bottle","🧴"),
    picture("Apple","🍎"),picture("Scissors","✂️"),picture("Clock","🕰️"),picture("Key","🔑"),
  ];
  const fruit=[
    picture("Apple","🍎"),picture("Banana","🍌"),picture("Grapes","🍇"),picture("Pear","🍐"),
    picture("Lemon","🍋"),picture("Strawberry","🍓"),picture("Peach","🍑"),picture("Cherries","🍒"),
  ];
  const icons=[
    picture("Duck","🦆"),picture("Frog","🐸"),picture("Bee","🐝"),picture("Butterfly","🦋"),
    picture("Turtle","🐢"),picture("Rabbit","🐇"),picture("Tiger","🐅"),picture("Elephant","🐘"),
  ];
  const directions=["North","East","South","West"];
  function hash(value){
    let n=2166136261;
    for(const x of value)n=Math.imul(n^x.codePointAt(0),16777619);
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
    function int(min,max){return min+Math.floor(next()*(max-min+1));}
    function mix(a){
      const b=a.slice();
      for(let i=b.length-1;i>0;i--){const j=int(0,i);[b[i],b[j]]=[b[j],b[i]];}
      return b;
    }
    return {int,mix,pick:a=>a[int(0,a.length-1)]};
  }
  function opts(rng,question,answer,distractors){
    const list=rng.mix([answer,...distractors]);
    if(list.length!==4||new Set(list.map(label)).size!==4)throw new Error("Expected four distinct choices for "+question);
    return {
      options:list,
      fields:[{id:"answer",type:"single_choice",prompt:question,options:list.map((v,i)=>({id:LETTERS[i],label:label(v)}))}],
      correct:{answer:LETTERS[list.indexOf(answer)]},
    };
  }
  function number(question,answer,max=100,min=0){
    return {fields:[{id:"count",type:"integer",prompt:question,min,max}],correct:{count:answer}};
  }
  function ordered(question,answer,palette){
    const ids=answer.map(label);
    return {
      fields:[{id:"order",type:"ordered_tokens",prompt:question,length:ids.length,tokens:palette.map(v=>({
        id:label(v),label:label(v),art:typeof v==="object"&&v.emoji?"emoji":typeof v==="object"&&v.shape?"shape":"text",
        emoji:v.emoji,shape:v.shape,colour:v.colour
      }))}],
      correct:{order:ids},
    };
  }
  function panels(lines,more={}){
    return {type:"panels",lines,...more};
  }
  const cards=(items,more={})=>({type:"cards",items,...more});
  const flash=(items,beat,more={})=>({type:"flash",items,beat,...more});
  const snaps=(first,second,view,more={})=>({type:"snapshots",first,second,view,gap:700,...more});
  function spec(name,skill,theme,intro,question,scene,response,feedback,more={}){
    return {title:name,skill,theme,intro,watchHint:scene.hint||question,question,scene,...response,feedback,...more};
  }
  function streamCount(d,rng,type){
    const cases={
      "firefly":{
        title:"Firefly Hunt",skill:"Sustained attention",theme:"mint",intro:"Count the bright fireflies as they flash.",
        hit:i=>({name:"",emoji:"🐞",signal:"GLOW",colour:"gold"}),miss:i=>({name:"",emoji:"🐞",signal:"REST",colour:"purple"}),
        question:"How many fireflies glowed?",explain:n=>n+" fireflies glowed.",length:6,beat:1150,
      },
      "crossing":{
        title:"Crossing Guard",skill:"Response control",theme:"rose",intro:"Count each walker who appears under the green light.",
        hit:i=>({name:"",emoji:"🚶",signal:"GO",colour:"green"}),
        miss:i=>i%2?{name:"",emoji:"🚶",signal:"STOP",colour:"red"}:{name:"",emoji:"🚲",signal:"GO",colour:"green"},
        question:"How many walkers had a green light?",explain:n=>n+" walkers appeared with the green light.",length:7,beat:1100,
      },
      "animal-tally":{
        title:"Pond Tally",skill:"Selective attention",theme:"sky",intro:"Count the ducks that pass by. Watch for the other animals.",
        hit:i=>({name:"",emoji:"🦆"}),miss:i=>({name:"",emoji:i%2?"🐸":"🐢"}),
        question:"How many ducks passed?",explain:n=>n+" ducks passed.",length:7,beat:1000,
      },
      "blink-code":{
        title:"Badge Flash",skill:"Visual discrimination",theme:"orchid",intro:"Count stars with a dot in their centre.",
        hit:i=>({name:"",shape:"star",colour:"gold",dot:true}),miss:i=>({name:"",shape:i%2?"star":"diamond",colour:"gold",dot:i%2===0}),
        question:"How many dotted stars appeared?",explain:n=>n+" cards had both a star and a centre dot.",length:8,beat:950,
      },
      "number-flag":{
        title:"Number Flag",skill:"Selective attention",theme:"sun",intro:"Count numbers that are even and appear with a blue flag.",
        hit:i=>({name:String(2*rng.int(2,15)),signal:"BLUE FLAG",colour:"blue"}),
        miss:i=>i%2?{name:String(2*rng.int(2,15)-1),signal:"BLUE FLAG",colour:"blue"}:{name:String(2*rng.int(2,15)),signal:"PINK FLAG",colour:"pink"},
        question:"How many even numbers had a blue flag?",explain:n=>n+" cards met both conditions.",length:9,beat:1100,
      },
      "signal-flip":{
        title:"Signal Reversal",skill:"Rule switching",theme:"rose",intro:"Under GO count circles. Under SWITCH count triangles.",
        hit:i=>i%2?{name:"",shape:"circle",signal:"GO",colour:"green"}:{name:"",shape:"triangle",signal:"SWITCH",colour:"red"},
        miss:i=>i%2?{name:"",shape:"triangle",signal:"GO",colour:"green"}:{name:"",shape:"circle",signal:"SWITCH",colour:"red"},
        question:"How many cards matched their signal?",explain:n=>n+" cards matched the rule on their signal.",length:10,beat:1100,
      },
      "silent-count":{
        title:"Pair Sum Scan",skill:"Concentration",theme:"aqua",intro:"Count cards where the two numbers add to a multiple of 3.",
        hit:i=>{const a=rng.int(2,17),sum=3*Math.ceil((a+2)/3)+3*rng.int(0,4);return {name:a+"   +   "+(sum-a)};},
        miss:i=>{const a=rng.int(2,17),sum=3*Math.ceil((a+2)/3)+rng.pick([1,2]);return {name:a+"   +   "+(sum-a)};},
        question:"How many sums were multiples of 3?",explain:n=>n+" sums were divisible by 3.",length:8,beat:1450,
      },
      "focus-filter":{
        title:"Focus Filter",skill:"Selective attention",theme:"plum",intro:"Count cards that meet exactly one rule. Look for a star or a gold card.",
        hit:i=>i%2?{name:"",shape:"star",colour:"blue"}:{name:"",shape:"diamond",colour:"gold"},
        miss:i=>i%2?{name:"",shape:"star",colour:"gold"}:{name:"",shape:"diamond",colour:"blue"},
        question:"How many met exactly one rule?",explain:n=>n+" cards were a star or gold and met exactly one rule.",length:10,beat:1000,
      },
    };
    const k=cases[type];
    const count=rng.int(2,Math.min(6,k.length-2));
    const hit=new Set(rng.mix(range(k.length)).slice(0,count));
    const items=range(k.length).map(i=>hit.has(i)?k.hit(rng.int(0,9)):k.miss(rng.int(0,9)));
    const scene=flash(items,k.beat,{hint:k.intro,art:type==="firefly"?"fireflies":"cards"});
    return spec(k.title,k.skill,k.theme,k.intro,k.question,scene,number(k.question,count,k.length),k.explain(count),{watchMs:k.length*k.beat,conceal:true});
  }
  function badgeScan(d,rng){
    const cells=range(12).map((_,i)=>({name:"",shape:rng.pick(["circle","diamond","triangle"]),colour:rng.pick(["blue","pink","purple"]),dot:i%2===0}));
    const hit=rng.int(0,cells.length-1);
    cells[hit]={name:"",shape:"star",colour:"gold",dot:true};
    const question="Which tile held the gold star?";
    return spec("Star in the Crowd","Visual search","sky","Scan the board. Remember the number of the gold star’s tile.",question,
      cards(cells,{cols:4,numbered:true,hint:"Find the gold star."}),number(question,hit+1,12,1),
      "The gold star was on tile "+(hit+1)+".",{watchMs:5000,conceal:true,answerScene:cards(range(12).map(()=>({name:""})),{cols:4,numbered:true})});
  }
  function relay(d,rng){
    const palette=["Red","Blue","Gold","Green"];
    const rule=["Ink","Word"];
    const cues=range(6).map((_,i)=>{
      const word=rng.pick(palette),ink=rng.pick(palette.filter(v=>v!==word));
      return {name:word.toUpperCase(),ink:ink.toLowerCase(),signal:rule[i%2].toUpperCase(),colour:"purple",word,inkName:ink};
    });
    const answer=cues.map((c,i)=>i%2?c.word:c.inkName);
    const question="What were the six responses?";
    return spec("Colour Rule Relay","Selective attention","orchid","Use the cue above each word. INK means its colour. WORD means its written name.",question,
      flash(cues,1150,{hint:"Read the rule above each word."}),ordered(question,answer,palette),
      "The order was "+answer.join(", ")+".",{watchMs:6900,answerMs:15500,conceal:true});
  }
  function shelf(d,rng,type){
    const isBackpack=type==="backpack", pool=isBackpack?school:toys;
    const set=rng.mix(pool).slice(0,d.index<2?4:5);
    const changed=rng.pick(set);
    const replacement=rng.pick(pool.filter(x=>!set.includes(x)));
    const second=isBackpack?set.map(x=>x===changed?replacement:x):set.filter(x=>x!==changed);
    const answer=isBackpack?replacement:changed;
    const wrong=rng.mix(set.filter(x=>x!==answer&&(!isBackpack||x!==changed))).slice(0,3);
    const question=isBackpack?"Which item was added?":"Which toy disappeared?";
    const view=d.index<2?3300:2900;
    const scene=snaps(set,second,view,{before:"FIRST LOOK",after:isBackpack?"CHECK AGAIN":"LOOK AGAIN",hint:"Compare what you see."});
    return spec(isBackpack?"Backpack Check":"Toy Shelf",isBackpack?"Change detection":"Visual memory","rose",
      isBackpack?"Look inside the bag. It will open again with a new item.":"Remember the toys. Look again to see which toy has gone.",
      question,scene,opts(rng,question,answer,wrong),
      label(answer)+(isBackpack?" was added to the bag.":" disappeared from the shelf."),
      {watchMs:2*view+scene.gap,conceal:true,answerMs:11300});
  }
  function partners(d,rng){
    const left=rng.mix(toys).slice(0,4),right=rng.mix(icons).slice(0,4);
    const pairs=left.map((item,i)=>({left:item,right:right[i]}));
    const chosen=rng.int(0,pairs.length-1),question="Which animal was its partner?";
    return spec("Picture Partners","Associative memory","aqua","Remember the animal paired with each toy.",question,
      {type:"pairs",pairs,hint:"Look at each toy and its partner."},
      opts(rng,question,right[chosen],right.filter((_,i)=>i!==chosen)),
      label(right[chosen])+" was paired with the "+label(left[chosen]).toLowerCase()+".",
      {watchMs:6300,conceal:true,answerScene:cards([left[chosen]],{caption:"FIND ITS PARTNER"})});
  }
  function swap(d,rng){
    const before=rng.mix(toys).slice(0,6);
    const [a,b]=rng.mix(range(6)).slice(0,2).sort((x,y)=>x-y);
    const after=before.map((v,i)=>i===a?before[b]:i===b?before[a]:v);
    const pairs=range(6).flatMap(i=>range(6).filter(j=>j>i).map(j=>[i,j]));
    const list=pairs.map(([i,j])=>(i+1)+" and "+(j+1));
    const correct=(a+1)+" and "+(b+1),question="Which two tiles traded places?";
    const scene=snaps(before,after,2800,{cols:3,numbered:true,before:"BEFORE",after:"AFTER",hint:"Remember the two tiles that trade places."});
    return spec("Spot the Swap","Visual comparison","sky","Compare the two picture grids. Exactly two pictures trade places.",question,scene,
      opts(rng,question,correct,rng.mix(list.filter(x=>x!==correct)).slice(0,3)),
      "Tiles "+correct+" traded places.",{watchMs:6300,conceal:true});
  }
  function parcel(d,rng){
    const pictures=rng.mix(toys).slice(0,4);
    const key=rng.mix(["A","B","C","D"]);
    const length=d.index>=5?3:2;
    const code=range(length).map(()=>rng.int(0,3));
    const answer=code.map(i=>key[i]).join(" ");
    const possible=key.flatMap(a=>key.flatMap(b=>length===2?[a+" "+b]:key.map(c=>a+" "+b+" "+c)));
    const question="What is the letter code?";
    return spec("Parcel Code","Symbol memory","plum","Learn the picture-to-letter key. Use it to read a code after the key disappears.",question,
      {type:"pairs",pairs:pictures.map((v,i)=>({left:v,right:{name:key[i]}})),hint:"Remember each picture’s letter."},
      opts(rng,question,answer,rng.mix(possible.filter(x=>x!==answer)).slice(0,3)),
      "The parcel pictures stand for "+answer+".",
      {watchMs:6200,conceal:true,answerScene:cards(code.map(i=>pictures[i]),{caption:"DECODE THESE PICTURES"})});
  }
  function sequence(d,rng,type){
    const named={
      "recipe-recall":["Recipe Recall","Ordered memory","sun",fruit,4,"Remember the ingredients as they go in."],
      "lock-sequence":["Lock Sequence","Working memory","plum",SHAPES.map((s,i)=>shape(s,COLOURS[i])),d.index>=8?6:5,"Remember the shapes. Enter every other shape, starting with the first."],
      "where-next":["After That","Sequential recall","mint",toys,5,"Remember the pictures. You will be asked what followed one of them."],
    }[type];
    const [name,skill,theme,values,length,intro]=named;
    const shown=rng.mix(values).slice(0,length);
    const task=type==="where-next"?rng.int(0,length-2):-1;
    const answer=type==="lock-sequence"?shown.filter((_,i)=>i%2===0):shown;
    const question=task<0?"Which pictures, in order?":"What came straight after this?";
    const response=task<0?ordered(question,answer,values):opts(rng,question,shown[task+1],rng.mix(shown.filter((_,i)=>i!==task&&i!==task+1)).slice(0,3));
    const beat=d.index<=3?1250:1050;
    return spec(name,skill,theme,intro,question,flash(shown,beat,{hint:intro}),response,
      task<0?"The answer order was "+answer.map(label).join(", ")+".":label(shown[task+1])+" came straight after "+label(shown[task])+".",
      {watchMs:length*beat,conceal:true,answerMs:14200,answerScene:task<0?null:cards([shown[task]],{caption:"WHAT FOLLOWED THIS PICTURE?"})});
  }
  function compass(d,rng){
    const start=rng.int(0,3);
    const turns=rng.mix(["Left","Right","Half-turn","Right","Left"]).slice(0,d.index>=5?4:3);
    const shift={Left:3,Right:1,"Half-turn":2};
    const answer=directions[(start+turns.reduce((sum,v)=>sum+shift[v],0))%4];
    const question="Which way are you facing now?";
    const scene=flash(turns.map((v,i)=>({name:v,signal:"TURN "+(i+1),colour:"blue"})),1450,{
      hint:"Start facing "+directions[start]+". Turn without moving.",
      lead:{name:"Face "+directions[start],signal:"START",colour:"green"},leadMs:1650,
    });
    return spec("Compass Courier","Mental orientation","sky","Start facing "+directions[start]+". Follow each turn in your head.",question,
      scene,opts(rng,question,answer,directions.filter(x=>x!==answer)),
      "The final direction was "+answer.toLowerCase()+".",{watchMs:scene.leadMs+turns.length*1450,conceal:true});
  }
  function crosscheck(d,rng,type){
    const values=rng.mix(d.index>=8?school:toys).slice(0,6);
    const idx=rng.int(0,5);
    const step=type==="grid-witness"?rng.pick([idx<3?"below":"above"]):rng.pick(idx%3===0?["right"]:idx%3===2?["left"]:["left","right"]);
    const change={below:3,above:-3,left:-1,right:1}[step];
    const relation=step==="left"||step==="right"?"to the "+step+" of":step;
    const wanted=values[idx+change],question="Which picture was "+relation+" the "+label(values[idx]).toLowerCase()+"?";
    return spec(type==="grid-witness"?"Grid Witness":"Neighbour Recall","Spatial memory","rose",
      "Study the picture grid. The question about two neighbours will appear after it is covered.",question,
      cards(values,{cols:3,hint:"Remember which pictures share an edge."}),
      opts(rng,question,wanted,rng.mix(values.filter(x=>x!==wanted&&x!==values[idx])).slice(0,3)),
      label(wanted)+" was "+relation+" the "+label(values[idx]).toLowerCase()+".",
      {watchMs:5700,conceal:true,answerMs:12000});
  }
  function train(d,rng){
    const pair=rng.mix(["circle","star","triangle","diamond"]).slice(0,2);
    const shapes=pair.map((s,i)=>shape(s,["pink","blue"][i]));
    const loop=rng.pick([[0,1],[0,0,1],[0,1,1]]);
    const length=2*loop.length+rng.int(0,2);
    const offset=rng.int(0,loop.length-1);
    const sequence=range(length).map(i=>shapes[loop[(i+offset)%loop.length]]);
    const correct=shapes[loop[(length+offset)%loop.length]];
    const other=shapes.find(v=>v!==correct);
    const options=[other,...SHAPES.filter(s=>!pair.includes(s)).slice(0,2).map((s,i)=>shape(s,["gold","green"][i]))];
    const question="Which carriage comes next?";
    return spec("Colour Train","Pattern reasoning","aqua","Watch the train carriages. Find the repeating pattern.",question,
      flash(sequence,1120,{hint:"Find the repeating pattern."}),
      opts(rng,question,correct,options),"The pattern continues with the "+label(correct).toLowerCase()+".",
      {watchMs:1120*length,conceal:true});
  }
  function fruitSort(d,rng){
    const pairs=[
      [fruit[0],fruit[3]],[fruit[1],fruit[4]],[fruit[0],fruit[5]],[fruit[2],fruit[7]],
    ];
    const picked=rng.pick([0,1,2]);
    const target=pairs[picked][0];
    const correct=pairs[picked][1];
    let color,wrong;
    if(picked===1){color="yellow";wrong=[fruit[2],fruit[5],fruit[7]];}
    else if(picked===2){color="red";wrong=[fruit[1],fruit[2],fruit[3]];}
    else{
      // The apple and pear are a visual size/sort pair only when the given rule is shown.
      color="green";wrong=[fruit[0],fruit[1],fruit[2]];
      const choice=opts(rng,"Which picture goes in the green basket?",fruit[3],wrong);
      return spec("Fruit Basket Sort","Classification","mint","The green basket is for green fruit. Choose the matching picture.","Which fruit matches the green basket?",
        panels([{name:"GREEN BASKET",emoji:"🧺",colour:"green"}]),choice,"The pictured pear is green.",{keep:true});
    }
    const question="Which fruit matches the "+color+" basket?";
    return spec("Fruit Basket Sort","Classification","mint","Sort fruit by the colour shown on the card.",question,
      panels([{name:color.toUpperCase()+" BASKET",emoji:"🧺",colour:color==="yellow"?"gold":"red"},{name:"Example",emoji:target.emoji}]),
      opts(rng,question,correct,wrong),"The pictured "+label(correct).toLowerCase()+" is "+color+".",{keep:true});
  }
  function bridge(d,rng){
    const answer=rng.int(2,4),one=rng.int(2,3),span=one+answer;
    const question="Which plank fills the gap?";
    return spec("Bridge Builder","Part-whole reasoning","sun","A plank is already in place. Choose the plank that fills the open gap.",question,
      {type:"bridge",span,used:one,hint:"Count the empty spaces."},
      opts(rng,question,{name:answer+" blocks",units:answer},[answer-1,answer+1,answer+2].map(n=>({name:n+" blocks",units:n}))),
      one+" blocks plus "+answer+" blocks fill all "+span+" spaces.",{keep:true});
  }
  function shapeFit(d,rng){
    const tetros=[
      [[0,0],[0,1],[1,0]],[[0,0],[0,1],[0,2]],[[0,0],[1,0],[2,0]],[[0,0],[1,0],[1,1]],
    ];
    const correct=rng.int(0,3);
    const hole=tetros[correct].map(([r,c])=>(r+1)*4+c+1);
    const question="Which piece fits as shown?";
    const options=tetros.map((cells,i)=>({name:"Piece "+(i+1),bitmap:cells}));
    return spec("Shape Pieces","Spatial problem solving","orchid","Fill the empty cells with one piece. Keep the piece facing the same way.",question,
      {type:"shape-board",size:4,hole,hint:"Match the white cells."},opts(rng,question,options[correct],options.filter((_,i)=>i!==correct)),
      "Piece "+(correct+1)+" has the same shape and orientation as the gap.",{keep:true});
  }
  function numberMachine(d,rng){
    const factor=d.index<4?1:rng.int(2,4),add=rng.int(2,8);
    const starts=rng.mix(range(10).map(n=>n+1)).slice(0,4);
    const f=x=>x*factor+add;
    const question="Which number comes out?";
    const rows=starts.slice(0,3).map(n=>[String(n),String(f(n))]);
    rows.push([String(starts[3]),"?"]);
    const result=f(starts[3]);
    const wrong=[result-1,result+1,result+factor+1];
    return spec("Number Machine","Inductive reasoning","mint","Find the same rule in all three examples. Use it on the final input.",question,
      {type:"table",head:["IN","OUT"],rows,hint:"Each row uses the same rule."},
      opts(rng,question,String(result),wrong.map(String)),
      (factor===1?"The machine adds "+add+".":"The machine multiplies by "+factor+" and adds "+add+".")+" The output is "+result+".",{keep:true});
  }
  function market(d,rng){
    const amount=rng.pick([20,25,30,40,50]);
    const prices=[rng.int(3,8),rng.int(4,9)];
    const answer=amount-prices[0]-prices[1];
    const question="How much change is due?";
    return spec("Market Change","Practical problem solving","sun","Use the prices and the money paid to work out the change.",question,
      panels([{name:"Paid "+amount+" rupees",emoji:"💰"},{name:"Apple costs "+prices[0]+" rupees",emoji:"🍎"},{name:"Banana costs "+prices[1]+" rupees",emoji:"🍌"}]),
      opts(rng,question,answer+" rupees",[answer-1,answer+1,answer+prices[1]].filter((x,i,a)=>a.indexOf(x)===i).map(x=>x+" rupees")),
      "The two items cost "+(prices[0]+prices[1])+" rupees, leaving "+answer+" rupees.",{keep:true});
  }
  function clock(d,rng){
    const start=rng.int(7,11);
    const minutes=rng.pick([20,30,40,50]),duration=rng.pick([15,25,35]);
    const total=start*60+minutes+duration;
    const fmt=n=>Math.floor(n/60)+":"+String(n%60).padStart(2,"0");
    const question="When does the activity end?";
    return spec("Clock Catch","Time reasoning","sky","Add the activity’s length to its starting time.",question,
      panels([{name:"Starts at "+fmt(start*60+minutes),emoji:"🕰️"},{name:"Lasts "+duration+" minutes",emoji:"⏳"}]),
      opts(rng,question,fmt(total),[total-10,total+10,total+20].map(fmt)),
      duration+" minutes after "+fmt(start*60+minutes)+" is "+fmt(total)+".",{keep:true});
  }
  function balance(d,rng){
    const mass=rng.int(2,6),brick=rng.int(2,4),unit=rng.int(2,4),total=mass*unit+brick;
    const question="How much does one blue block weigh?";
    return spec("Balance Shop","Equality reasoning","rose","Both sides of the scale have the same weight. Work out one blue block.",question,
      {type:"balance",unit,brick,total,hint:"The scale is balanced."},
      opts(rng,question,mass+" kg",[mass-1,mass+1,mass+2].map(n=>n+" kg")),
      "Remove the "+brick+" kg weight from "+total+" kg, then divide by "+unit+". One block weighs "+mass+" kg.",{keep:true});
  }
  function turnKey(d,rng){
    const start=rng.int(0,3);
    const turns=rng.pick([[1,1],[3,1],[1,2],[3,2]]);
    const direction=DIRECTIONS[(start+turns.reduce((a,b)=>a+b,0))%4];
    const question="Where will the key point?";
    const brief=turns.map(t=>t===2?"Half a turn":t===1?"Quarter turn clockwise":"Quarter turn anticlockwise");
    return spec("Turn the Key","Mental rotation","plum","Remember the key’s direction. Work out the two turns in order.",question,
      flash([{name:"Start",direction:DIRECTIONS[start],signal:"START",colour:"pink"},...brief.map((v,i)=>({name:v,signal:"TURN "+(i+1),colour:"purple"}))],1750,
        {hint:"Turn the key in your head."}),
      opts(rng,question,title(direction),DIRECTIONS.filter(v=>v!==direction).map(title)),
      "After both turns the key points "+direction+".",{watchMs:5250,conceal:true});
  }
  function fold(d,rng){
    const size=4, row=rng.int(0,3),col=rng.int(0,1);
    const a=row*size+col,b=row*size+(size-1-col);
    const question="Which two holes will appear?";
    const possible=range(size*size).flatMap(i=>range(size*size).filter(j=>j>i).map(j=>(i+1)+" and "+(j+1)));
    const answer=(a+1)+" and "+(b+1);
    return spec("Paper Fold Punch","Spatial reasoning","orchid","Fold the right half onto the left. A hole is punched on the marked tile. Imagine unfolding it.",question,
      {type:"fold",size,punch:a,hint:"Unfold across the dotted line."},
      opts(rng,question,answer,rng.mix(possible.filter(v=>v!==answer)).slice(0,3)),
      "The hole reflects across the centre fold to tile "+(b+1)+".",{keep:true});
  }
  function route(d,rng){
    const edges=[
      ["S","A",rng.int(1,4)],["S","B",rng.int(1,4)],["A","C",rng.int(1,4)],["B","C",rng.int(1,4)],
      ["A","F",rng.int(7,10)],["B","F",rng.int(7,10)],["C","F",rng.int(1,4)],
    ];
    const cost=(a,b)=>edges.find(x=>x[0]===a&&x[1]===b)[2];
    const routes=[["S","A","F"],["S","B","F"],["S","A","C","F"],["S","B","C","F"]];
    const sums=()=>routes.map(p=>p.slice(1).reduce((n,v,i)=>n+cost(p[i],v),0));
    let totals=sums();
    // Add a small cost to a tied branch until exactly one route is cheapest.
    while(totals.filter(v=>v===Math.min(...totals)).length>1){
      const at=totals.indexOf(Math.min(...totals)),path=routes[at];
      edges.find(e=>e[0]===path.at(-2)&&e[1]==="F"&&path.at(-2)!=="C")
        ?edges.find(e=>e[0]===path.at(-2)&&e[1]==="F")[2]++
        :edges.find(e=>e[0]===path[1]&&e[1]==="C")[2]++;
      totals=sums();
    }
    const best=totals.indexOf(Math.min(...totals)),question="Which route has the lowest cost?";
    const options=routes.map(p=>p.join("–"));
    return spec("Route Cost","Planning and optimisation","aqua","Add the edge costs. Choose the cheapest route from S to F.",question,
      {type:"network",edges,hint:"Find the lowest total cost."},
      opts(rng,question,options[best],options.filter((_,i)=>i!==best)),
      options[best]+" costs "+totals[best]+", the lowest total.",{keep:true,answerMs:14000});
  }
  function code(d,rng){
    const n=rng.int(1,5),mid=rng.int(1,4),last=n+1;
    const digits=n+""+mid+last;
    const question="Which code opens the lock?";
    const variants=[(n+1)+""+mid+last,n+""+(mid+1)+last,n+""+mid+n];
    return spec("Code Breaker","Deductive reasoning","plum","Use all three clues to choose the only possible three-digit code.",question,
      panels([{name:"The last digit is one above the first."},{name:"The middle digit is "+mid+"."},{name:"The digit sum is "+(n+mid+last)+"."}],{reveal:true}),
      opts(rng,question,digits,variants),"The first digit is "+n+", the middle is "+mid+", and the last is "+last+".",{keep:true});
  }
  function ratio(d,rng){
    const teams=["Red","Blue","Gold","Green"];
    const sizes=[10,15,20,25];
    const wins=rng.mix([2,3,4,5]);
    const scales=rng.mix([1,2,3,4]);
    const rows=teams.map((name,i)=>{
      const played=sizes[i]*scales[i],won=wins[i]*scales[i];
      return [name,won,played];
    });
    const rates=rows.map(([,won,played])=>won/played);
    // Guarantee a single best rate without relying on rounded percentages.
    const champ=rng.int(0,3);
    rows[champ][1]=Math.round(rows[champ][2]*.7);
    const question="Which team won the largest share?";
    return spec("Data Comparisons","Critical data reasoning","sky","Compare the fraction of matches each team won.",question,
      {type:"table",head:["TEAM","WON","PLAYED"],rows,hint:"Compare won ÷ played."},
      opts(rng,question,teams[champ],teams.filter((_,i)=>i!==champ)),
      teams[champ]+" won "+rows[champ][1]+" out of "+rows[champ][2]+", the greatest share.",{keep:true,answerMs:13700});
  }
  function adjacency(d,rng){
    const cols=4,rows=3;
    const axis=rng.int(0,1),line=rng.int(0,axis?1:2);
    const a=axis?line+1:line*cols+rng.int(0,1);
    const step=axis?cols:1;
    const b=a+2*step,answer=a+step+1;
    const question="Which tile shares an edge with both stars?";
    const cells=range(cols*rows).map(i=>i===a||i===b?{name:"",shape:"star",colour:"gold"}:{name:""});
    const pool=range(cols*rows).map(i=>i+1).filter(x=>![answer,a+1,b+1].includes(x));
    return spec("Shared Edge","Spatial reasoning","aqua","Find the one tile that shares a side with both starred tiles.",question,
      cards(cells,{cols,numbered:true,hint:"Use shared sides."}),
      opts(rng,question,"Tile "+answer,rng.mix(pool).slice(0,3).map(n=>"Tile "+n)),
      "Tile "+answer+" shares one side with each star’s tile.",{keep:true});
  }
  function packing(d,rng){
    const capacity=rng.int(3,6);
    const packs=rng.int(3,5);
    const need=(packs-1)*capacity+rng.int(1,capacity-1);
    const question="What is the fewest boxes needed?";
    return spec("Packing Puzzle","Practical problem solving","rose","Work out how many boxes are needed, including a partly filled box.",question,
      panels([{name:need+" objects to pack",emoji:"🎾"},{name:"Each box holds "+capacity,emoji:"📦"}]),
      opts(rng,question,packs+" boxes",[packs-1,packs+1,packs+2].map(n=>n+" boxes")),
      (packs-1)+" full boxes hold "+((packs-1)*capacity)+". One more box holds the rest.",{keep:true});
  }
  function leastWaste(d,rng){
    const need=rng.int(14,23), totals=rng.mix([need-1,need+1,need+3,need+5]),names=["A","B","C","D"];
    const rows=totals.map((n,i)=>[names[i],rng.int(1,5),n]);
    const question="Which pack leaves the least spare?";
    const correct=names[totals.indexOf(need+1)];
    return spec("Least Waste","Constraint reasoning","mint","You need at least "+need+" sheets. Buy one pack. Minimise the spare sheets.",question,
      {type:"table",head:["PACK","SHEETS"],rows:rows.map(([a,,n])=>[a,n]),hint:"You need at least "+need+" sheets.",answerHint:"You need at least "+need+" sheets."},
      opts(rng,question,"Pack "+correct,names.filter(x=>x!==correct).map(x=>"Pack "+x)),
      "Pack "+correct+" supplies "+(need+1)+" sheets and leaves just one spare.",{keep:true});
  }
  function resourcePlan(d,rng){
    const time=rng.int(11,17),space=rng.int(12,21);
    const rows=rng.mix([
      {time:time-2,size:space+1,valid:true},{time:time+1,size:space+4,valid:false},
      {time:time-1,size:space-2,valid:false},{time:time+2,size:space-1,valid:false},
    ]);
    const names=["A","B","C","D"],best=rows.findIndex(p=>p.valid),question="Which plan meets both limits?";
    return spec("Resource Plan","Multi-constraint planning","plum","You have at most "+time+" minutes and need at least "+space+" seats.",question,
      {type:"table",head:["PLAN","MINUTES","SEATS"],rows:rows.map((p,i)=>[names[i],p.time,p.size]),
        hint:"At most "+time+" minutes and at least "+space+" seats.",answerHint:"At most "+time+" minutes and at least "+space+" seats."},
      opts(rng,question,"Plan "+names[best],names.filter((_,i)=>i!==best).map(v=>"Plan "+v)),
      "Plan "+names[best]+" takes "+rows[best].time+" minutes and provides "+rows[best].size+" seats.",{keep:true,answerMs:14400});
  }
  function chance(d,rng){
    const r=rng.pick([2,3,4,5]);
    const bags=rng.mix([[r,r],[r+1,3*r],[r+2,r],[r,2*r]]);
    const names=["A","B","C","D"],correct=bags.findIndex(([b,w])=>b>w);
    const question="Which bag gives blue the best chance?";
    return spec("Chance Pick","Probability reasoning","sky","Pick one counter at random. Compare the blue share in the four bags.",question,
      {type:"table",head:["BAG","BLUE","WHITE"],rows:bags.map(([b,w],i)=>[names[i],b,w]),hint:"Compare blue with the total in each bag."},
      opts(rng,question,"Bag "+names[correct],names.filter((_,i)=>i!==correct).map(v=>"Bag "+v)),
      "Only Bag "+names[correct]+" contains more blue than white, so it has the greatest blue share.",{keep:true,answerMs:13700});
  }
  function gate(d,rng){
    const variant=rng.int(0,2);
    const conditions=[
      {rule:"The lamp lights when both switches are on.",answer:"Both on",others:["Both off","Only A on","Only B on"]},
      {rule:"The alarm sounds when at least one switch is on.",answer:"Both off",others:["Both on","Only A on","Only B on"]},
      {rule:"The lamp lights when exactly one switch is on.",answer:"Only A on",others:["Both on","Both off","Neither switch is on twice"]},
    ];
    const k=conditions[variant];
    const question=variant===1?"Which setting keeps the alarm silent?":"Which setting lights the lamp?";
    const wrong=variant===2?["Both on","Both off","Only A off and B off"]:k.others;
    // For the exactly-one case the prompt fixes B in the off position.
    const special=variant===2;
    const safeWrong=special?["A off, B off","A off, B on","A on, B on"]:wrong;
    const correct=special?"A on, B off":k.answer;
    return spec("Switch Circuit","Boolean logic","sun","Apply the rule to switches A and B.",question,
      panels([{name:k.rule,emoji:variant===1?"🔔":"💡"},...(special?[{name:"Keep switch B off."}]:[])]),
      opts(rng,question,correct,safeWrong),
      special?"With B off, A must be on to light the lamp.":k.rule+" Choose "+correct.toLowerCase()+".",{keep:true});
  }
  function counterexample(d,rng){
    const examples=[
      ["Every even number is a multiple of 4.","6",["8","12","16"],"Six is even and has a remainder of two when divided by four."],
      ["Every multiple of 3 is odd.","12",["9","15","21"],"Twelve is a multiple of three and is even."],
      ["Every two-digit number with a 5 is divisible by 5.","52",["25","50","55"],"Fifty-two contains a five and is not divisible by five."],
      ["The product of any two even numbers is above 10.","2 × 4",["2 × 6","4 × 4","6 × 8"],"Two times four equals eight, so the rule does not always hold."],
    ];
    const [rule,good,bad,explain]=rng.pick(examples),question="Which example disproves the rule?";
    return spec("Counterexample","Critical reasoning","orchid","Find a case that breaks the claim.",question,
      panels([{name:rule,emoji:"💬"}]),opts(rng,question,good,bad),explain,{keep:true});
  }
  function stepOrder(d,rng){
    const themes=[
      [picture("Get paper","📄"),picture("Draw","✏️"),picture("Colour it","🖍️"),"The picture needs an outline before it is coloured."],
      [picture("Find a cup","🥤"),picture("Pour water","💧"),picture("Drink","🥛"),"You need the cup first, then the water, then you can drink."],
      [picture("Get a pot","🪴"),picture("Add soil","🟫"),picture("Add the seed","🌱"),"Put soil in the pot before adding the seed."],
    ];
    const [a,b,c,feedback]=rng.pick(themes);
    const prompt="Put the steps in order.";
    return spec("First, Next, Last","Sequence planning","aqua","Choose the order that makes these steps work.",prompt,
      cards(rng.mix([a,b,c]),{cols:3,caption:"PUT THE STEPS IN ORDER"}),
      ordered(prompt,[a,b,c],rng.mix([a,b,c])),feedback,{keep:true,answerMs:11800});
  }
  const stories={
    "tool-choice":{
      name:"Tool for the Job",skill:"Practical reasoning",theme:"sun",
      items:[
        [["The puzzle piece must stay dry.","The shelf is above your reach."],"What helps you reach it?",picture("Step stool","🪜"),[picture("Umbrella","☂️"),picture("Spoon","🥄"),picture("Torch","🔦")],"A stable step stool raises you up to the shelf."],
        [["Two strips must be the same length."],"What should you use?",picture("Ruler","📏"),[picture("Clock","🕰️"),picture("Cup","☕"),picture("Torch","🔦")],"A ruler lets you compare the lengths."],
        [["A paper model is ready to stick together."],"What holds two paper tabs together?",picture("Glue","🧴"),[picture("Clock","🕰️"),picture("Ruler","📏"),picture("Comb","🪮")],"Glue joins the paper tabs."],
      ],
    },
    "odd-card":{
      name:"Which Does Not Belong?",skill:"Classification",theme:"rose",
      items:[
        [["Three numbers are even."],"Which one is different?","13",["8","12","16"],"Thirteen is odd. The others are even."],
        [["Three numbers are multiples of 5."],"Which one is different?","18",["10","20","25"],"Eighteen has a remainder when divided by five."],
        [["Three shapes have straight sides."],"Which one is different?",shape("circle","pink"),[shape("diamond","blue"),shape("triangle","green"),shape("star","gold")],"The circle has a curved edge."],
      ],
    },
    "garden-test":{
      name:"Garden Test",skill:"Fair-test reasoning",theme:"mint",
      items:[
        [["Test how sunlight affects two plants.","Use identical plants and pots."],"Which plan tests sunlight fairly?","Change light and keep watering equal",["Change light and watering","Use two different plants","Give both the same light"],"Changing light while holding watering and the plants constant tests the effect of light."],
        [["Test whether a paper plane’s wing size changes flight distance."],"Which plan is the fair test?","Same throw and paper, different wings",["Different paper and wings","Different throws and wings","Same wings, different room"],"Keep the paper and throw constant and change the wing size."],
        [["Test how water temperature affects dissolving."],"Which plan isolates temperature?","Equal sugar and water, different temperatures",["More sugar in the warm cup","Less water in the cold cup","Use salt in one cup"],"Equal sugar and water amounts let you compare the effect of temperature."],
      ],
    },
    "timetable-fix":{
      name:"Timetable Fix",skill:"Scheduling",theme:"aqua",
      items:[
        [["The room is free from 10:20 to 11:00.","The quiz takes 25 minutes."],"Which start time fits?","10:30",["10:05","10:15","10:40"],"Starting at 10:30 ends at 10:55, inside the free slot."],
        [["The hall is free from 2:15 to 3:00.","The rehearsal takes 30 minutes."],"Which slot fits?","2:20–2:50",["2:05–2:35","2:35–3:05","2:45–3:15"],"The 2:20–2:50 rehearsal fits entirely within the free time."],
        [["Use the library between 9:00 and 9:40.","Set-up takes 10 minutes and the activity takes 20."],"Which start fits both tasks?","9:05",["8:55","9:15","9:20"],"Thirty minutes after 9:05 is 9:35, before the slot closes."],
      ],
    },
    "survey-detective":{
      name:"Survey Detective",skill:"Critical data reasoning",theme:"sky",
      items:[
        [["The school wants to find the most popular sport.","The first survey asked only the cricket team."],"What gives a fairer picture?","Ask students from every class",["Ask only team captains","Ask the cricket team again","Ask only the winning team"],"Including students from across the school gives a wider range of views."],
        [["Find how pupils travel to school.","The survey asked only children waiting for the bus."],"What improves the sample?","Ask pupils using several travel modes",["Ask only bus drivers","Ask the same bus queue twice","Ask only cyclists"],"A sample with several travel modes can better represent the school."],
        [["Choose a library book topic for the whole grade.","Only one reading club voted."],"Which next step helps?","Collect responses from all sections",["Double the club’s votes","Ask one librarian to guess","Ask the same club next week"],"Responses from all sections reduce the influence of one club’s preferences."],
      ],
    },
    "evidence-lab":{
      name:"Evidence Lab",skill:"Evaluating evidence",theme:"plum",
      items:[
        [["A group claims Route A is quicker than Route B."],"Which evidence best tests the claim?","Repeated timed trips on both routes",["Photos of the route signs","One pupil’s guess","The route names"],"Timed trips on both routes provide direct evidence about journey time."],
        [["A team claims a new box holds more balls."],"Which evidence best tests the claim?","Count same-size balls in both full boxes",["Compare the box colours","Ask who likes the new box","Measure only the lids"],"Counting the same balls in both boxes compares their capacity directly."],
        [["A shop claims its bag can carry more books."],"Which comparison is most useful?","Use the same books in both bags",["Use thin books in one bag","Compare bag colours","Count shelf labels"],"Using the same books gives a comparable test of the bags."],
      ],
    },
    "label-logic":{
      name:"Mixed-Up Labels",skill:"Deductive reasoning",theme:"sun",
      items:[
        [["Bags contain only apples, only pears, or both.","Every label is wrong.","You draw a pear from the bag labelled BOTH."],"What is in the bag labelled BOTH?","Only pears",["Only apples","Both fruits","Cannot tell yet"],"The BOTH label is wrong, so the bag contains one fruit type. Drawing a pear identifies it."],
        [["Boxes contain circles, stars, or both.","Each label is wrong.","A star comes out of the box labelled BOTH."],"What is in the box labelled BOTH?","Only stars",["Only circles","Both shapes","Cannot tell yet"],"The BOTH label is wrong. A star identifies the only shape in that box."],
        [["Packets hold blue, pink, or mixed counters.","All three labels are wrong.","A blue counter comes from the MIXED packet."],"What does the MIXED packet hold?","Only blue",["Only pink","Blue and pink","Cannot tell yet"],"The mixed label is wrong, so the packet holds one colour. The blue counter identifies it."],
      ],
    },
    "assumption":{
      name:"Assumption Check",skill:"Critical thinking",theme:"orchid",
      items:[
        [["Team A has a higher average score than Team B."],"Which claim needs more evidence?","Every A player scored more than every B player",["A’s average is higher","Scores were compared","The result uses an average"],"An average does not tell you whether every individual score is higher."],
        [["Four pupils prefer the new game in one small trial."],"Which claim goes beyond the evidence?","Every child in the school prefers it",["Four pupils preferred it","The trial was small","More pupils could be asked"],"A small trial does not establish what every pupil prefers."],
        [["One seedling with more light grew taller."],"Which claim needs more testing?","Every plant grows taller in more light",["One seedling grew taller","Light differed in the trial","Height was observed"],"One observation is insufficient to make a claim about every plant."],
      ],
    },
    "budget-logic":{
      name:"Budget Builder",skill:"Decision making",theme:"sun",
      items:[
        [["You have 35 rupees.","You must buy a 14-rupee pen and one notebook."],"Which notebook gives most pages within budget?","40 pages for 20 rupees",["60 pages for 23 rupees","30 pages for 18 rupees","20 pages for 16 rupees"],"The pen leaves 21 rupees. The 40-page option offers the most pages within that amount."],
        [["You have 50 rupees.","Keep 12 rupees for travel."],"Which activity offers most time within budget?","35 minutes for 36 rupees",["45 minutes for 40 rupees","25 minutes for 30 rupees","20 minutes for 22 rupees"],"After saving 12 rupees, 38 remain. The 35-minute choice is the longest within budget."],
        [["You can spend 60 rupees.","A ticket costs 24 rupees."],"Which snack pack gives most pieces within budget?","8 pieces for 34 rupees",["10 pieces for 38 rupees","6 pieces for 30 rupees","4 pieces for 22 rupees"],"The ticket leaves 36 rupees. Eight pieces is the most within that budget."],
      ],
    },
    "fair-measure":{
      name:"Fair Measurement",skill:"Critical comparison",theme:"mint",
      items:[
        [["Two pupils want to compare how far their toy cars roll."],"What makes the distance comparison fair?","Release both cars from the same line",["Start each car at a different line","Push one car harder","Use two different units"],"A shared start and the same release conditions make the distances comparable."],
        [["Compare two classroom lengths."],"What makes the measurements comparable?","Use the same unit for both",["Mix centimetres and steps","Measure only one room","Start at different wall points"],"The same unit makes the two lengths directly comparable."],
        [["Compare the amount of rain on two days."],"Which method is most consistent?","Use the same gauge in the same place",["Move the gauge indoors on one day","Change gauges halfway","Read only the cloud colour"],"The same gauge and location reduce changes caused by the measuring method."],
      ],
    },
    "plan-check":{
      name:"Plan Check",skill:"Constraint checking",theme:"sky",
      items:[
        [["Visit the hall before the library.","Visit the garden after the library."],"Which plan follows both rules?","Hall, library, garden",["Garden, hall, library","Library, hall, garden","Hall, garden, library"],"Only this order puts the hall before the library and the garden after it."],
        [["Start with packing.","Take a break after checking.","Check after packing."],"Which plan works?","Pack, check, break",["Check, pack, break","Break, pack, check","Pack, break, check"],"The instructions require packing first, then checking, then a break."],
        [["Display the chart before the talk.","Set up the stand before displaying the chart."],"Which plan works?","Stand, chart, talk",["Chart, stand, talk","Talk, chart, stand","Stand, talk, chart"],"The stand comes first, then the chart and finally the talk."],
      ],
    },
  };
  function story(d,rng,type,ordinal){
    const source=stories[type];
    const index=(hash(type+"|"+d.code)+Math.floor((ordinal-1)/4))%source.items.length;
    const [context,question,answer,wrong,feedback]=source.items[index];
    return spec(source.name,source.skill,source.theme,"Read the situation and use the clues to choose an answer.",question,
      panels(context.map(name=>({name})),{reveal:true}),
      opts(rng,question,answer,wrong),feedback,{keep:true,watchMs:d.index<4?5800:7000,answerMs:d.index<4?10800:13900});
  }
  function fact(d,rng,topic,ordinal){
    const bank=knowledge[topic];
    const index=(hash(topic+"|"+d.code)+Math.floor((ordinal-1)/4))%bank.items.length;
    const q=bank.items[index];
    const hint=bank.mode==="claims"?"Check each claim carefully.":bank.mode==="picture"?"Look at the picture.":"Use what you know.";
    const scene=q.clues.length
      ?panels(q.clues.map(name=>({name})),{reveal:bank.mode==="reveal",hint})
      :cards([{name:"",emoji:q.symbol||bank.symbol}],{hint});
    const intro={
      picture:"Look at the picture and choose the answer.",
      reveal:"Read the clues as they appear. Work out what they describe.",
      pair:"Use what you know to make the correct match.",
      claims:"Read the choices carefully and check the facts.",
      apply:"Use what you know to solve this situation.",
    }[bank.mode];
    return spec(bank.title,"General knowledge",bank.mode==="picture"?"sky":bank.mode==="reveal"?"orchid":"mint",
      intro,q.prompt,scene,opts(rng,q.prompt,q.choices[0],q.choices.slice(1)),q.feedback,
      {keep:true,watchMs:bank.mode==="reveal"?6300:4400,answerMs:d.index<4?11200:13700,topic});
  }

  const custom={
    "firefly":(d,r)=>streamCount(d,r,"firefly"),"crossing":(d,r)=>streamCount(d,r,"crossing"),
    "animal-tally":(d,r)=>streamCount(d,r,"animal-tally"),"blink-code":(d,r)=>streamCount(d,r,"blink-code"),
    "number-flag":(d,r)=>streamCount(d,r,"number-flag"),"signal-flip":(d,r)=>streamCount(d,r,"signal-flip"),
    "silent-count":(d,r)=>streamCount(d,r,"silent-count"),"focus-filter":(d,r)=>streamCount(d,r,"focus-filter"),
    "scan-badge":badgeScan,"filter-relay":relay,"toy-shelf":(d,r)=>shelf(d,r,"toy-shelf"),
    "backpack":(d,r)=>shelf(d,r,"backpack"),"picture-partners":partners,"spot-swap":swap,"parcel-code":parcel,
    "recipe-recall":(d,r)=>sequence(d,r,"recipe-recall"),"lock-sequence":(d,r)=>sequence(d,r,"lock-sequence"),
    "where-next":(d,r)=>sequence(d,r,"where-next"),"compass":compass,
    "grid-witness":(d,r)=>crosscheck(d,r,"grid-witness"),"memory-crosscheck":(d,r)=>crosscheck(d,r,"memory-crosscheck"),
    "colour-train":train,"fruit-sort":fruitSort,"bridge-builder":bridge,"shape-fit":shapeFit,"number-machine":numberMachine,
    "market-change":market,"clock-catch":clock,"scale-shop":balance,"turn-key":turnKey,"paper-fold":fold,"route-cost":route,
    "code-breaker":code,"data-ratios":ratio,"board-adjacency":adjacency,"packing":packing,"least-waste":leastWaste,
    "resource-plan":resourcePlan,"chance-pick":chance,"logic-gate":gate,"counterexample":counterexample,"step-order":stepOrder,
  };
  const rotation={
    YLP:[
      ["firefly","toy-shelf","colour-train","bridge-builder","animal-homes"],
      ["animal-tally","picture-partners","fruit-sort","tool-choice","animal-clues"],
      ["crossing","backpack","shape-fit","step-order","everyday-world"],
      ["blink-code","picture-memory","mirror-turn","one-move","weather-watch"],
    ],
    "PL-1":[
      ["crossing","picture-partners","fruit-sort","mirror-turn","sky-explorer"],
      ["scan-badge","toy-shelf","colour-train","clock-catch","nature-matches"],
      ["animal-tally","recipe-recall","bridge-builder","tool-choice","weather-watch"],
      ["track-target","spot-swap","board-adjacency","shape-fit","animal-clues"],
    ],
    "PL-2":[
      ["parcel-code","spot-swap","shape-fit","market-change","india-symbols"],
      ["blink-code","picture-memory","number-machine","tool-choice","weather-order"],
      ["scan-badge","backpack","board-adjacency","packing","planet-order"],
      ["ink-colour","recipe-recall","odd-card","clock-catch","nature-matches"],
    ],
    "PL-3":[
      ["track-target","backpack","number-machine","clock-catch","planet-riddle"],
      ["ink-colour","parcel-code","pattern-predictor","market-change","india-symbols"],
      ["number-flag","compass","scale-shop","packing","water-cycle"],
      ["scan-badge","where-next","shape-fit","one-move","planet-order"],
    ],
    "PL-4":[
      ["ink-colour","compass","scale-shop","turn-key","water-cycle"],
      ["number-flag","spot-swap","number-machine","least-waste","heritage-detective"],
      ["arrow-switch","lock-sequence","rule-detective","packing","planet-riddle"],
      ["blink-code","where-next","finish-line-logic","garden-test","weather-order"],
    ],
    "IM-1":[
      ["arrow-switch","spot-the-change","finish-line-logic","garden-test","india-landmarks"],
      ["signal-flip","compass","route-cost","one-move","planet-order"],
      ["silent-count","paper-fold","rule-detective","budget-logic","heritage-detective"],
      ["scan-badge","recipe-recall","timetable-fix","fair-measure","fact-pair"],
    ],
    "IM-2":[
      ["signal-flip","lock-sequence","pathfinder","timetable-fix","space-fact-check"],
      ["ink-colour","grid-witness","code-breaker","survey-detective","india-landmarks"],
      ["focus-filter","compass","scale-shop","least-waste","earth-clock"],
      ["silent-count","spot-swap","logic-gate","plan-check","science-evidence"],
    ],
    "IM-3":[
      ["silent-count","paper-fold","route-cost","survey-detective","ocean-map"],
      ["arrow-switch","memory-crosscheck","code-breaker","chance-pick","space-fact-check"],
      ["filter-relay","lock-sequence","data-ratios","garden-test","earth-clock"],
      ["track-target","grid-witness","number-machine","budget-logic","fact-pair"],
    ],
    "IM-4":[
      ["focus-filter","memory-crosscheck","code-breaker","evidence-lab","earth-clock"],
      ["signal-flip","paper-fold","route-cost","counterexample","science-evidence"],
      ["filter-relay","lock-sequence","logic-gate","resource-plan","which-source"],
      ["arrow-switch","grid-witness","label-logic","assumption","ocean-map"],
    ],
    "MM-1":[
      ["double-challenge","label-logic","data-ratios","one-move","cricket-calls"],
      ["filter-relay","grid-witness","code-breaker","resource-plan","space-fact-check"],
      ["focus-filter","paper-fold","route-cost","assumption","which-source"],
      ["silent-count","memory-crosscheck","logic-gate","survey-detective","heritage-detective"],
    ],
    "MM-2":[
      ["filter-relay","grid-witness","counterexample","resource-plan","science-evidence"],
      ["focus-filter","memory-crosscheck","data-ratios","chance-pick","cricket-calls"],
      ["signal-flip","label-logic","logic-gate","evidence-lab","which-source"],
      ["double-challenge","paper-fold","route-cost","assumption","earth-clock"],
    ],
    // Bloomers: picture formats only (counting, picture memory, pattern,
    // matching, placing); the knowledge slot uses the picture GK banks.
    BLM:[
      ["firefly","toy-shelf","colour-train","bridge-builder","animal-homes"],
      ["animal-tally","picture-partners","shape-fit","fruit-sort","everyday-world"],
      ["crossing","backpack","colour-train","bridge-builder","sky-explorer"],
      ["blink-code","spot-swap","shape-fit","fruit-sort","animal-homes"],
    ],
  };
  const sheetOrder=[[0,1,2,3,4],[2,0,4,1,3],[1,3,0,2,4],[4,0,3,2,1]];
  function schedule(level,ordinal){
    const plan=rotation[level];
    const row=(ordinal-1)%4;
    const cycle=Math.floor((ordinal-1)/4);
    const shifts=[1,2,0,1,2];
    return sheetOrder[(row+cycle)%4].map(i=>plan[(row+(cycle%3)*shifts[i])%4][i]);
  }
  function addPhases(raw,d){
    const ready=quantise(Math.max(3200,Math.min(5200,raw.intro.length*48)));
    // Bloomers: longer watch and answer windows (not for the A-Z quiz, which
    // carries its own timings for each level).
    const stretch=d.young&&!raw.ownTiming?YOUNG_STRETCH:1;
    const phases=[["ready","Get ready",ready],["watch",raw.keep?(raw.readLabel||"Read the clues"):"Watch",(raw.watchMs||5900)*stretch]];
    if(raw.conceal)phases.push(["mask","Keep it in mind",1100]);
    phases.push(["answer","Answer",(raw.answerMs||(d.index<3?11300:12800))*stretch],["done","Time’s up",1350]);
    let duration_ms=0;
    return {phases:phases.map(([name,label,len])=>{
      const start_ms=duration_ms;
      duration_ms+=quantise(len);
      return {name,label,start_ms,end_ms:duration_ms};
    }),get duration_ms(){return duration_ms;}};
  }
  // ---------------------------------------------------------------- A-Z quiz
  // Lesson n of a level takes letter n (A = lesson 1 ... Z = lesson 26) in its
  // one knowledge slot. bandStart moves letter A to a later lesson: MM-2 inside
  // MM-L1 is built with {lessonNumber:16, bandStart:16}, so lesson 16 is A.
  // After Z (and before bandStart) the slot keeps its reviewed GK topic, as in
  // schema 3, so those activities are unchanged.
  function letterFor(ordinal,options){
    const start=options.bandStart===undefined?1:Number(options.bandStart);
    if(!Number.isSafeInteger(start)||start<1)throw new RangeError("bandStart must be a lesson number from 1.");
    const n=ordinal-start;
    return n>=0&&n<26?ALPHABET[n]:null;
  }
  const azItems=new Map((bank.az||[]).map(item=>[item.level+":"+item.letter,item]));
  const azThemes=["sky","mint","sun","rose","plum","aqua","orchid"];
  function quizAnswer(item){
    const prompt=item.prompt;
    if(item.answer_type==="single_choice"){
      const options=item.options.map(o=>({name:o.label,...(o.emoji?{emoji:o.emoji}:{})}));
      return {
        options,
        fields:[{id:"answer",type:"single_choice",prompt,options:item.options.map(o=>({id:o.id,label:o.label}))}],
        correct:{answer:item.accepted_answers},
      };
    }
    if(item.answer_type==="integer"){
      return {fields:[{id:"answer",type:"integer",prompt,min:item.min??0,max:item.max??9999}],correct:{answer:item.accepted_answers}};
    }
    const field={id:"answer",type:"short_text",prompt,max_length:30,allowed:"letters, digits, spaces, hyphen, apostrophe"};
    if(item.display_letter)field.starts_with=item.letter;
    return {fields:[field],correct:{answer:item.accepted_answers},textFields:["answer"]};
  }
  function quizChallenge(item,kind){
    const letterShown=Boolean(item.display_letter&&item.letter);
    const typed=item.answer_type==="short_text";
    const intro=kind==="az"
      ?(letterShown
        ?(typed?"Read the question. Type an answer that starts with the letter shown.":"Read the question. The answer starts with the letter shown.")
        :(typed?"Read the question, then type your answer.":"Read the question, then choose your answer."))
      :(typed?"Read the science question, then type your answer.":"Read the science question, then choose your answer.");
    const scene={
      type:"letter",
      letter:letterShown?item.letter:null,
      picture:item.image&&item.image.emoji?{emoji:item.image.emoji}:null,
      caption:item.topic,
      hint:"The question stays on screen while you answer.",
      answerHint:typed?"Type the whole answer in MathPath.":item.answer_type==="integer"?"Enter the number in MathPath.":"Choose A, B, C or D in MathPath.",
    };
    const response=quizAnswer(item);
    return {
      title:kind==="az"?"A to Z: "+item.letter:"Science Quiz",
      skill:item.skill,
      theme:kind==="az"?azThemes[ALPHABET.indexOf(item.letter)%azThemes.length]:"aqua",
      intro,watchHint:scene.hint,question:item.prompt,scene,...response,feedback:item.explanation,
      keep:true,ownTiming:true,readLabel:"Read the question",
      watchMs:item.timing_ms.read_ms,answerMs:item.timing_ms.answer_ms,
      quiz:{id:item.id,kind,letter:item.letter||null,topic:item.topic,region:item.region},
    };
  }
  // The practice library (optional, never scored): every A-Z question of a
  // level plus its science set, with hints and explanations (keys stay with
  // the key data; see export).
  function practiceLibrary(levelCode){
    const az=(bank.az||[]).filter(item=>item.level===levelCode).sort((a,b)=>a.letter.localeCompare(b.letter));
    const science=(bank.science||[]).filter(item=>item.level===levelCode).sort((a,b)=>a.id.localeCompare(b.id));
    const sets=[];
    if(az.length)sets.push({code:"AZ",title:"A to Z",items:az});
    if(science.length)sets.push({code:"SCIENCE",title:"Science: "+science[0].strand,items:science});
    return {level:levelCode,pack_version:PACK_VERSION,sets};
  }
  function quizItem(id){
    return [...(bank.az||[]),...(bank.science||[])].find(item=>item.id===id)||null;
  }
  function buildLesson(levelCode,lessonId,options={}){
    const level=levels.find(l=>l.code===levelCode);
    if(!level)throw new RangeError("Choose a MathPath level.");
    const lesson=String(lessonId??"").trim();
    if(!lesson||lesson.length>64||/[\u0000-\u001f\u007f]/.test(lesson))throw new RangeError("Enter a lesson number or ID with 1–64 characters.");
    const match=lesson.match(/^(?:lesson[ _-]*)?(\d+)$/i);
    const ordinal=options.lessonNumber===undefined?(match?Number(match[1]):1+hash(lesson)%1000):Number(options.lessonNumber);
    if(!Number.isSafeInteger(ordinal)||ordinal<1||ordinal>100000)throw new RangeError("Enter a lesson number from 1 to 100,000.");
    let classicSet;
    const ids=schedule(levelCode,ordinal);
    // The knowledge slot (exactly one per lesson) takes the lesson's A-Z letter.
    const slot=ids.findIndex(format=>Boolean(knowledge[format]));
    const letter=letterFor(ordinal,options);
    const azItem=letter&&slot>=0?azItems.get(levelCode+":"+letter):null;
    // A lesson with fewer than five sheets keeps its knowledge slot: if the
    // slot falls past the last sheet, it moves to the last sheet and that
    // sheet's activity takes the slot's old place (and is then dropped).
    const sheets=options.sheets===undefined?ids.length:Number(options.sheets);
    if(!Number.isSafeInteger(sheets)||sheets<1||sheets>ids.length)throw new RangeError("sheets must be from 1 to "+ids.length+".");
    const order=ids.map((format,i)=>({format,slot:i===slot}));
    if(slot>=sheets)[order[slot],order[sheets-1]]=[order[sheets-1],order[slot]];
    const challenges=order.slice(0,sheets).map(({format,slot:isSlot},i)=>{
      const worksheet=i+1;
      if(isSlot&&azItem){
        const id="bs"+VERSION+":"+levelCode+":"+encodeURIComponent(lesson)+":sheet"+worksheet+":"+azItem.id.split(":")[0]+"-"+azItem.letter;
        const raw=quizChallenge(azItem,"az");
        const {correct,feedback,watchMs,answerMs,conceal,textFields,ownTiming,readLabel,...challenge}=raw;
        const common={id,format:"az-quiz",worksheet_number:worksheet,index:worksheet,level:levelCode,lesson,lesson_number:ordinal};
        const key={fields:correct,feedback,max_points:challenge.fields.length};
        if(textFields)key.text_fields=textFields;
        return withVoice({...challenge,...addPhases(raw,level),...common,kind:"worksheet-scene",key},levelCode);
      }
      const id=ID_PREFIX+":"+levelCode+":"+encodeURIComponent(lesson)+":sheet"+worksheet+":"+format;
      const common={id,format,worksheet_number:worksheet,index:worksheet,level:levelCode,lesson,lesson_number:ordinal};
      const rng=random(id);
      const build=custom[format];
      const raw=build?build(level,rng):stories[format]?story(level,rng,format,ordinal):knowledge[format]?fact(level,rng,format,ordinal):null;
      if(!raw){
        classicSet ||= classic.buildLesson(levelCode,lesson);
        const old=classicSet.challenges.find(c=>c.kind===format);
        if(!old)throw new Error("Missing challenge format "+format);
        return withVoice({...old,...common},levelCode);
      }
      const {correct,feedback,watchMs,answerMs,conceal,...challenge}=raw;
      return withVoice({...challenge,...addPhases(raw,level),...common,kind:"worksheet-scene",
        key:{fields:correct,feedback,max_points:challenge.fields.length}},levelCode);
    });
    return {schema_version:VERSION,pack_version:PACK_VERSION,level:levelCode,lesson,lesson_number:ordinal,
      ...(options.bandStart!==undefined?{band_start:Number(options.bandStart)}:{}),worksheets:challenges.length,challenges};
  }
  // Read-aloud text (F5) for Bloomers, YLP and PL-1: the activity's own
  // instructions, nothing else, so it never gives an answer, a memory cue or
  // a colour word to look out for. An A-Z question is itself the instruction
  // (it stays on screen and holds no answer), so it is read out too; other
  // formats' questions come after the watch phase and are never read early.
  // Added last, so the rest of each activity is unchanged.
  function withVoice(challenge,levelCode){
    if(!READ_ALOUD.has(levelCode))return challenge;
    const words=challenge.quiz?challenge.intro+" "+challenge.question:challenge.intro;
    return {...challenge,spoken_intro:words};
  }
  function forPortal(set){
    return {
      manifest:{...set,challenges:set.challenges.map(({key,...data})=>{
        const {start_ms,end_ms}=data.phases.find(p=>p.name==="answer");
        return {...data,placement:"after_worksheet",response_window:{start_ms,end_ms}};
      })},
      answer_key:{schema_version:VERSION,pack_version:PACK_VERSION,level:set.level,lesson:set.lesson,lesson_number:set.lesson_number,
        challenges:Object.fromEntries(set.challenges.map(c=>[c.id,c.key]))},
    };
  }
  const formatCount=new Set(Object.values(rotation).flat(2)).size;
  return {VERSION,PACK_VERSION,levels,rotation,formatCount,buildLesson,forPortal,score:classic.score,normaliseText:classic.normaliseText,
    schedule,letterFor,practiceLibrary,quizItem,quizChallenge,SHAPES,COLOURS,LETTERS,ALPHABET};
});
