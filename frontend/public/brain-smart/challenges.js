(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.BrainSmart = api;
})(globalThis, function () {
  "use strict";
  const VERSION = 2;
  const SHAPES = ["star", "circle", "triangle", "diamond", "moon", "heart"];
  const COLOURS = ["blue", "pink", "gold", "green", "purple", "red"];
  const INKS = {blue:"#195CCB", pink:"#BF267F", gold:"#B77700", green:"#087E54", purple:"#7540BF", red:"#C7284B"};
  const DIRECTIONS = ["up", "right", "down", "left"];
  const LETTERS = ["A","B","C","D"];
  const levelRows = [
    ["YLP", "Young Learner", 2, 1700, 2, 3, 2, 1350, 3, 2, 3, 3, 4, 4, 2, 2, 3],
    ["PL-1", "Preparatory 1", 3, 1500, 2, 4, 3, 1250, 3, 2, 3, 4, 4, 4, 3, 2, 3],
    ["PL-2", "Preparatory 2", 3, 1350, 3, 4, 3, 1150, 4, 3, 3, 4, 4, 4, 3, 3, 4],
    ["PL-3", "Preparatory 3", 4, 1250, 3, 5, 4, 1100, 5, 3, 3, 4, 4, 5, 4, 3, 4],
    ["PL-4", "Preparatory 4", 4, 1150, 3, 6, 4, 1000, 5, 3, 4, 4, 4, 5, 4, 4, 4],
    ["IM-1", "Intermediate 1", 5, 1100, 3, 6, 5, 950, 6, 3, 4, 5, 5, 5, 5, 4, 5],
    ["IM-2", "Intermediate 2", 5, 1000, 3, 7, 5, 900, 6, 3, 4, 5, 5, 5, 5, 5, 5],
    ["IM-3", "Intermediate 3", 6, 950, 4, 7, 6, 850, 7, 4, 4, 5, 5, 5, 5, 5, 5],
    ["IM-4", "Intermediate 4", 6, 900, 4, 8, 6, 800, 8, 4, 4, 6, 5, 6, 6, 5, 6],
    ["MM-1", "Master 1", 7, 850, 4, 9, 7, 750, 9, 4, 5, 6, 6, 6, 6, 6, 6],
    ["MM-2", "Master 2", 7, 800, 4, 10, 8, 700, 10, 4, 5, 7, 6, 6, 6, 7, 6],
  ];
  const levels = levelRows.map(([
    code, name, cues, cueMs, trackSide, pieces, swaps, swapMs, pictures, grid,
    spatialSide, spatialTiles, racers, mazeSide, mathCards, memoryLength, colourCount
  ], index) => ({
    code, name, index, cues, cueMs, trackSide, pieces, swaps, swapMs, pictures, grid,
    spatialSide, spatialTiles, racers, mazeSide, mathCards, memoryLength, colourCount
  }));
  const range = n => Array.from({length:n},(_,i)=>i);
  const title = value => value[0].toUpperCase() + value.slice(1);
  const quantise = ms => Math.round(ms/50)*50;

  function seed(text) {
    let hash = 2166136261;
    for (const character of text) hash = Math.imul(hash ^ character.codePointAt(0), 16777619);
    return hash >>> 0;
  }
  function random(text) {
    let state = seed(text);
    function next() {
      state = (state + 0x6d2b79f5) | 0;
      let t = Math.imul(state ^ (state >>> 15), state | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    }
    function int(a,b) { return a + Math.floor(next()*(b-a+1)); }
    function shuffle(items) {
      const output = [...items];
      for (let i = output.length - 1; i > 0; i--) {
        const j = int(0,i);
        [output[i],output[j]] = [output[j],output[i]];
      }
      return output;
    }
    return {int, shuffle, pick: items => items[int(0,items.length-1)]};
  }

  function integer(id, prompt, min, max) {return {id,prompt,type:"integer",min,max};}
  function ordered(id,prompt,values,length,art) {
    return {
      id,prompt,type:"ordered_tokens",length,
      tokens:values.map(id=>({id:String(id),label:title(String(id)),art}))
    };
  }
  function single(id,prompt,labels) {
    return {id,prompt,type:"single_choice",options:labels.map((label,i)=>({id:LETTERS[i],label}))};
  }
  function graphicChoice(id,prompt,correct,wrong,rng) {
    const options = rng.shuffle([correct,...wrong]);
    const correctIndex = options.indexOf(correct);
    return {
      options, field:single(id,prompt,LETTERS.map(letter=>"Card "+letter)),
      answer:LETTERS[correctIndex]
    };
  }
  function cycle(values,count) {
    return range(count).map(i=>values[i%values.length]);
  }

  function inkColour(d,rng) {
    const colours=COLOURS.slice(0,d.colourCount);
    const cues=range(d.cues).map(()=>{
      const ink=rng.pick(colours);
      return {ink,other:rng.pick(colours.filter(c=>c!==ink)),shape:rng.pick(SHAPES)};
    });
    const answers=cues.map(c=>c.ink);
    return {
      title:d.index===0?"Colour Clash":"Ink Colour", skill:"Stroop", theme:"orchid",
      intro:d.index===0?"Remember the inside colours in the order they appear.":"Remember each word’s ink colour in the order the words appear.",
      watchHint:d.index===0?"Watch the inside colour.":"Remember the ink colour.",
      question:"What was the colour order?",
      watchMs:d.cues*d.cueMs, answerMs:11000+d.cues*850,
      data:{cues,mode:d.index===0?"shapes":"words",beatMs:d.cueMs},
      fields:[ordered("colours","Enter the colours in the order you saw them.",colours,d.cues,"colour")],
      answers:{colours:answers},feedback:answers.map(title).join(" → ")+".",
    };
  }
  function arrowSwitch(d,rng) {
    const values=d.index<4?["left","right"]:DIRECTIONS;
    const cues=range(d.cues).map((_,i)=>{
      const position=rng.pick(values);
      const direction=rng.pick(values.filter(a=>a!==position));
      const rule=d.index>=5 && i%2===1?"position":"direction";
      return {direction,position,rule};
    });
    const answers=cues.map(c=>c[c.rule]);
    return {
      title:"Arrow Switch",skill:"Directional attention",theme:"aqua",
      intro:d.index<5?"Remember which way each arrow points.":"Follow the cue on each card. POINTS means the arrow’s direction. SIDE means its position.",
      watchHint:d.index<5?"Remember the direction.":"Follow each card’s rule.",
      question:"Which directions, in order?",
      watchMs:d.cues*(d.cueMs+200),answerMs:10500+d.cues*950,
      data:{cues,beatMs:d.cueMs+200,showRules:d.index>=5},
      fields:[ordered("directions","Enter the directions in order.",values,d.cues,"direction")],
      answers:{directions:answers},feedback:answers.map(title).join(" → ")+".",
    };
  }
  function track(d,rng) {
    const side=d.trackSide, cells=range(side*side);
    const occupied=rng.shuffle(cells).slice(0,d.pieces);
    const initial=[...occupied];
    const steps=[];
    let lastTarget=-1;
    for (let i=0;i<d.swaps;i++) {
      const mover=d.index>=4 && i%4===2?rng.int(1,occupied.length-1):0;
      const a=occupied[mover];
      let neighbours=cells.filter(b=>Math.abs(b%side-a%side)+Math.abs(Math.floor(b/side)-Math.floor(a/side))===1);
      if (mover===0 && neighbours.length>1) neighbours=neighbours.filter(b=>b!==lastTarget);
      const b=rng.pick(neighbours);
      const other=occupied.indexOf(b);
      occupied[mover]=b;
      if (other!==-1) occupied[other]=a;
      steps.push({a,b});
      lastTarget=mover===0?a:lastTarget;
    }
    const end=occupied[0]+1;
    const cueMs=d.index===0?1500:1150;
    return {
      title:"Track the Target",skill:"Visual tracking",theme:"sky",
      intro:"Find the marked counter. Follow it as the counters move, then remember its final tile.",
      watchHint:"Follow the counter that started with a star.",
      question:"Which tile did it finish on?",
      watchMs:cueMs+d.swaps*d.swapMs+450,answerMs:9500+d.index*250,
      data:{side,initial,steps,swapMs:d.swapMs,cueMs},
      fields:[integer("tile","Enter the final tile number.",1,side*side)],
      answers:{tile:end},feedback:"The marked counter finished on tile "+end+".",
    };
  }
  function picture(d,rng) {
    const side=d.grid;
    const pool=SHAPES.flatMap(shape=>COLOURS.slice(0,d.colourCount).map(colour=>({shape,colour})));
    const locations=rng.shuffle(range(side*side)).slice(0,d.pictures);
    const cards=rng.shuffle(pool).slice(0,locations.length).map((card,i)=>({...card,cell:locations[i]}));
    const queries=rng.shuffle(cards).slice(0,d.index>=5?2:1);
    const labels=queries.map(c=>title(c.colour)+" "+c.shape);
    const answer=queries.map(q=>String(q.cell+1));
    const prompt=labels.join(", then ");
    return {
      title:"Picture Memory",skill:"Visual memory",theme:"rose",
      intro:d.index<5?"Remember where the "+labels[0].toLowerCase()+" appears.":"Remember the tiles. Two pictures will be named after the grid is covered.",
      watchHint:d.index<5?"Remember the "+labels[0].toLowerCase()+" tile.":"Remember which picture is on each tile.",
      question:"Which "+(queries.length===1?"tile":"tiles")+" held the picture"+(queries.length===1?"":"s")+"?",
      watchMs:d.index<5?4900-d.index*150:5300+(d.pictures-6)*100,answerMs:queries.length===1?10000:14700,
      data:{side,cards,queries},
      fields:queries.length===1
        ?[integer("tile",prompt+" tile number.",1,side*side)]
        :[ordered("tiles",prompt+". Enter their tile numbers in that order.",range(side*side).map(n=>n+1),2,"tile")],
      answers:queries.length===1?{tile:Number(answer[0])}:{tiles:answer},
      feedback:labels.map((name,i)=>name+" was on tile "+answer[i]).join(". ")+".",
    };
  }
  function pattern(d,rng) {
    let clues, correct, distractors;
    if (d.index===0) {
      const palette=rng.shuffle(SHAPES).slice(0,4);
      const colours=rng.shuffle(COLOURS).slice(0,4);
      const tiles=palette.map((shape,i)=>({shape,colour:colours[i],dots:0}));
      const form=rng.pick([[0,1],[0,0,1],[0,1,2]]).map(i=>tiles[i]);
      const cueCount=form.length===3?5:4;
      clues=cycle(form,cueCount);
      correct=form[cueCount%form.length];
      distractors=tiles.filter(tile=>tile!==correct);
    } else {
      const turn=rng.int(0,3);
      const colourCycle=rng.shuffle(COLOURS).slice(0,d.index>=7?3:2);
      const dotCycle=rng.shuffle([1,2,3]);
      const cueCount=d.index>=6?7:(d.index>=4?6:5);
      const getTile=i=>({
        direction:DIRECTIONS[(turn+i)%4], colour:colourCycle[i%colourCycle.length],
        dots:d.index>=4?dotCycle[i%3]:0,
      });
      clues=range(cueCount).map(getTile);
      correct=getTile(cueCount);
      const wrongDirection=DIRECTIONS[(turn+cueCount+1)%4];
      const wrongColour=colourCycle[(cueCount+1)%colourCycle.length];
      distractors=[
        {...correct,direction:wrongDirection}, {...correct,colour:wrongColour},
        d.index>=4?{...correct,dots:dotCycle[(cueCount+1)%3]}:{...correct,direction:wrongDirection,colour:wrongColour},
      ];
    }
    const ch=graphicChoice("tile","Choose the card that continues the pattern.",correct,distractors,rng);
    const label=(correct.direction?title(correct.direction)+" arrow":title(correct.shape))+", "+correct.colour+(correct.dots?" with "+correct.dots+" dots":"");
    const beatMs=d.index===0?1400:Math.max(1000,d.cueMs);
    return {
      title:"Pattern Predictor",skill:"Pattern reasoning",theme:"mint",
      intro:d.index===0?"Watch the repeating pattern and work out what comes next.":d.index<4?"Follow the arrow turns and repeating colours. Work out the next card.":"Track the turns, repeating colours and dot counts. Work out the next card.",
      watchHint:"Work out the repeating rule.", question:"Which card comes next?",
      watchMs:clues.length*beatMs,answerMs:12500+d.index*350,
      data:{cues:clues,beatMs,options:ch.options},
      fields:[ch.field],answers:{tile:ch.answer},feedback:"Card "+ch.answer+" follows the rule: "+label+".",
    };
  }
  function rule(d,rng) {
    const colours=COLOURS.slice(0,Math.max(d.colourCount,4));
    const shapes=SHAPES.slice(0,4);
    const conditions=[{kind:"shape",value:rng.pick(shapes)}];
    if (d.index>=1) conditions.push({kind:"colour",value:rng.pick(colours)});
    if (d.index>=3) conditions.push({kind:"dots",value:rng.int(1,3)});
    const need=d.index>=8?1:d.index>=5?2:conditions.length;
    const hits=card=>conditions.filter(c=>card[c.kind]===c.value).length;
    const candidates=shapes.flatMap(shape=>colours.flatMap(colour=>(d.index>=3?[1,2,3]:[1]).map(dots=>({shape,colour,dots}))));
    const correct=rng.pick(candidates.filter(c=>hits(c)===need));
    let wrongPool=candidates.filter(c=>hits(c)!==need && Math.abs(hits(c)-need)===1);
    if (d.index===0) {
      wrongPool=rng.shuffle(shapes.filter(s=>s!==correct.shape)).map(shape=>({...rng.pick(wrongPool.filter(c=>c.shape===shape))}));
    } else {
      wrongPool=rng.shuffle(wrongPool).sort((a,b)=>Number(b.shape===correct.shape)+Number(b.colour===correct.colour)+Number(b.dots===correct.dots)-Number(a.shape===correct.shape)-Number(a.colour===correct.colour)-Number(a.dots===correct.dots));
    }
    const ch=graphicChoice("card","Choose the one card that meets the rule.",correct,wrongPool.slice(0,3),rng);
    const ruleText=need===conditions.length?"Match "+(need===1?"the shape":"all "+need+" clues"):"Match exactly "+need+" of the "+conditions.length+" clues";
    return {
      title:"Rule Detective",skill:"Logical classification",theme:"sun",
      intro:"Study the rule and find the one card that fits.",watchHint:ruleText+".",
      question:"Which card fits the rule?",
      watchMs:7100+d.index*300,answerMs:9500+d.index*250,
      data:{conditions,need,ruleText,options:ch.options,showDots:d.index>=3},
      fields:[ch.field],answers:{card:ch.answer},
      feedback:"Card "+ch.answer+" fits the rule. It matches "+need+" "+(need===1?"clue":"clues")+".",
    };
  }
  const transformations = {
    same:{label:"Match it exactly",explain:"same position",xy:(r,c,n)=>[r,c]},
    flip:{label:"Mirror left to right",explain:"left-to-right reflection",xy:(r,c,n)=>[r,n-1-c]},
    flipV:{label:"Mirror top to bottom",explain:"top-to-bottom reflection",xy:(r,c,n)=>[n-1-r,c]},
    right:{label:"Turn 90° clockwise",explain:"90° clockwise turn",xy:(r,c,n)=>[c,n-1-r]},
    left:{label:"Turn 90° anticlockwise",explain:"90° anticlockwise turn",xy:(r,c,n)=>[n-1-c,r]},
    half:{label:"Turn 180°",explain:"half turn",xy:(r,c,n)=>[n-1-r,n-1-c]},
    flipRight:{label:"Mirror left to right, then turn 90° clockwise",explain:"reflection followed by a clockwise quarter-turn",xy:(r,c,n)=>[n-1-c,n-1-r]},
    flipLeft:{label:"Mirror left to right, then turn 90° anticlockwise",explain:"reflection followed by an anticlockwise quarter-turn",xy:(r,c,n)=>[c,r]},
  };
  function transform(tiles,side,operation) {
    return tiles.map(tile=>{
      const [r,c]=transformations[operation].xy(Math.floor(tile.cell/side),tile.cell%side,side);
      return {cell:r*side+c,colour:tile.colour};
    }).sort((a,b)=>a.cell-b.cell);
  }
  function spatial(d,rng) {
    const side=d.spatialSide;
    const operation=d.index===0?"same":d.index<=2?"flip":d.index<=4?"right":d.index<=7?rng.pick(["right","left","half"]):rng.pick(["flipRight","flipLeft"]);
    let base, correct, wrong;
    for (let tries=0;tries<100;tries++) {
      base=rng.shuffle(range(side*side)).slice(0,d.spatialTiles).map((cell,i)=>({cell,colour:i===0?"pink":"blue"})).sort((a,b)=>a.cell-b.cell);
      correct=transform(base,side,operation);
      const used=new Set([JSON.stringify(correct)]);
      wrong=[];
      for (const key of rng.shuffle(Object.keys(transformations))) {
        const sample=transform(base,side,key);
        const signature=JSON.stringify(sample);
        if (!used.has(signature)) {
          used.add(signature);
          wrong.push(sample);
        }
      }
      if (wrong.length>=3) break;
    }
    if (wrong.length<3) throw new Error("Spatial options could not be made distinct.");
    const ch=graphicChoice("card","Choose the transformed picture.",correct,wrong.slice(0,3),rng);
    return {
      title:d.index===0?"Picture Match":"Mirror & Turn",skill:"Spatial reasoning",theme:"orchid",
      intro:"Remember the tile picture. "+transformations[operation].label+" after it disappears.",
      watchHint:"Remember the coloured tiles.",question:"Which picture is correct?",
      watchMs:4900-d.index*150,answerMs:11700+d.index*550,
      data:{side,base,options:ch.options,operation,operationLabel:transformations[operation].label},
      fields:[ch.field],answers:{card:ch.answer},feedback:"Card "+ch.answer+" shows the "+transformations[operation].explain+".",
    };
  }
  function order(d,rng) {
    const finish=rng.shuffle(SHAPES).slice(0,d.racers);
    const clues=rng.shuffle(finish.slice(0,-1).map((name,i)=>[name,finish[i+1]]));
    const ordinal=d.index<2?1:rng.int(2,d.racers);
    const words=["first","second","third","fourth","fifth","sixth"];
    const chain=d.index>=5;
    const answerName=finish[ordinal-1];
    const options=rng.shuffle(finish.slice(0,4));
    const fields=chain?[ordered("order","Enter the complete finish order.",finish.slice().sort(),finish.length,"shape")]
      :[single("racer","Choose the shape that finished "+words[ordinal-1]+".",options.map(title))];
    return {
      title:"Finish Line Logic",skill:"Deductive reasoning",theme:"rose",
      intro:"Use the clues to work out the race result. Each arrow points from the earlier finisher to the later one.",
      watchHint:chain?"Work out the full finish order.":"Work out who finished "+words[ordinal-1]+".",
      question:chain?"What was the finish order?":"Who finished "+words[ordinal-1]+"?",
      watchMs:8100+d.index*450,answerMs:chain?15000+d.index*350:10500,
      data:{clues,options:chain?[]:options,ordinal,chain},
      fields,answers:chain?{order:finish}:{racer:LETTERS[options.indexOf(answerName)]},
      feedback:"Finish order: "+finish.map(title).join(" → ")+".",
    };
  }
  function maze(d,rng) {
    const size=d.mazeSide;
    const exits=rng.shuffle(range(size)).slice(0,4).sort((a,b)=>a-b);
    const exitIndex=rng.int(0,3);
    const exit=exits[exitIndex];
    const path=[0];
    const moves=rng.shuffle([...Array(exit).fill(1),...Array(size-2).fill(size)]);
    for (const step of [...moves,size]) path.push(path.at(-1)+step);
    const mod=d.index<3?2:d.index<7?rng.int(3,5):rng.int(4,8);
    const min=d.index>=8?20:0;
    const good=n=>n%mod===0 && n>min;
    const acceptable=range(d.index>=5?96:49).map(n=>n+1).filter(good);
    const rejected=range(d.index>=5?96:49).map(n=>n+1).filter(n=>!good(n));
    const valid=range(size*size).map(i=>path.includes(i)||(i<size*(size-1)&&rng.int(1,100)<=30+d.index*2));
    const tiles=valid.map(v=>rng.pick(v?acceptable:rejected));
    const ruleText=d.index===0?"Step on stars.":d.index<3?"Step on even numbers.":min?"Step on multiples of "+mod+" greater than "+min+".":"Step on multiples of "+mod+".";
    return {
      title:"Pathfinder",skill:"Rule-based reasoning",theme:"mint",
      intro:"Start at the top left. Move one tile right or down. "+ruleText,
      watchHint:ruleText+" Move right or down.",question:"Which exit can you reach?",
      watchMs:9600+d.index*600,answerMs:10000+d.index*200,
      data:{size,exits,tiles,valid,symbols:d.index===0,ruleText,mod,min},
      fields:[single("exit","Choose the reachable exit.",LETTERS.map(c=>"Exit "+c))],
      answers:{exit:LETTERS[exitIndex]},feedback:"Exit "+LETTERS[exitIndex]+" can be reached by following the rule.",
    };
  }
  function maths(d,rng) {
    const cues=[];
    let total=0;
    for (let i=0;i<d.mathCards;i++) {
      let n, part;
      if (d.index<=1) {
        n=rng.int(1,d.index===0?4:9);
        part=String(n);
      } else if (d.index<5) {
        n=rng.int(2,9+d.index*4);
        part=String(n);
      } else {
        const a=rng.int(3,4+d.index),b=rng.int(2,4+d.index);
        const kind=rng.int(0,d.index>=9?3:1);
        if (kind===0) {n=a*b;part=a+" × "+b;}
        if (kind===1) {n=a;part=(a*b)+" ÷ "+b;}
        if (kind===2) {n=a*2;part="20% of "+(a*10);}
        if (kind===3) {n=(a+3)*b;part="("+a+" + 3) × "+b;}
      }
      const subtract=i>0 && d.index>=2 && total>n && rng.int(0,2)===0;
      cues.push((i===0?"":subtract?"− ":"+ ")+part);
      total+=subtract?-n:n;
    }
    const beatMs=Math.max(d.index>=5?1650:1200,d.cueMs)+(d.index<2?250:0);
    return {
      title:"Flash Maths",skill:"Mental calculation",theme:"sun",
      intro:d.index<2?"Add the numbers as they appear. Keep the total in your head.":"Calculate each card. Use its leading sign to add or subtract the card’s value.",
      watchHint:"Keep a running total.",question:"What is the final total?",
      watchMs:cues.length*beatMs,answerMs:9800+d.index*500,
      data:{cues,beatMs},
      fields:[integer("total","Enter the final total.",0,3000)],
      answers:{total},feedback:"The final total is "+total+".",
    };
  }
  function difference(d,rng) {
    const side=d.grid;
    const first=range(side*side).map(()=>({shape:rng.pick(SHAPES.slice(0,4)),colour:rng.pick(COLOURS.slice(0,d.colourCount)),dots:d.index>=6?rng.int(1,3):0}));
    const changed=rng.int(0,first.length-1);
    const original=first[changed];
    const replacement=d.index>=6?{...original,dots:original.dots%3+1}:d.index>=3
      ?{...original,colour:rng.pick(COLOURS.slice(0,d.colourCount).filter(c=>c!==original.colour))}
      :{...original,shape:rng.pick(SHAPES.slice(0,4).filter(s=>s!==original.shape))};
    const second=first.map((card,i)=>i===changed?replacement:card);
    const viewMs=d.index>=7?3400-(d.index-7)*50:3500-d.index*100;
    return {
      title:"Spot the Change",skill:"Visual comparison",theme:"sky",
      intro:"Watch the first grid, then the second. Remember the number of the one tile that changes.",
      watchHint:"Compare the two pictures.",question:"Which tile changed?",
      watchMs:2*viewMs+650,answerMs:10000+d.index*250,
      data:{side,first,second,viewMs,gapMs:650},
      fields:[integer("tile","Enter the changed tile number.",1,side*side)],
      answers:{tile:changed+1},feedback:"Tile "+(changed+1)+" changed.",
    };
  }
  function dual(d,rng) {
    const shapes=SHAPES.slice(0,d.index>=5?6:4);
    const cues=range(d.memoryLength).map(()=>rng.pick(shapes));
    if (cues.every(shape=>shape===cues[0])) cues[cues.length-1]=rng.pick(shapes.filter(shape=>shape!==cues[0]));
    const a=rng.int(2,d.index<5?9:18),b=rng.int(2,d.index<5?7:12),c=rng.int(1,Math.min(9,a*b-1));
    const total=d.index===0?a:d.index<4?a+b:d.index<8?a*b-c:(a+b)*3-c;
    const problem=d.index===0?"":d.index<4?a+" + "+b:d.index<8?a+" × "+b+" − "+c:"("+a+" + "+b+") × 3 − "+c;
    const rule=d.index>=9?"Even total: last to first. Odd total: first to last.":d.index>=5?"Enter the shapes last to first.":"Enter the shapes first to last.";
    const reverse=d.index>=9?total%2===0:d.index>=5;
    const answer=reverse?cues.slice().reverse():cues;
    const beatMs=Math.max(d.cueMs,850);
    return {
      title:"Double Challenge",skill:"Dual-task reasoning",theme:"plum",
      intro:d.index===0?"Remember the shapes, then count the dots. Enter the count and the shapes in order.":"Remember the shapes, then solve the calculation. "+rule,
      watchHint:"Remember the shapes.",question:d.index===0?"Dot count and shape order":"Total and shape order",
      watchMs:cues.length*beatMs,solveMs:4400+d.index*100,answerMs:13000+d.index*800,
      data:{cues,beatMs,problem,dots:d.index===0?total:0,rule},
      fields:[
        integer("total",d.index===0?"Enter the dot count.":"Enter the total.",0,500),
        ordered("shapes",rule,shapes,cues.length,"shape"),
      ],
      answers:{total,shapes:answer},
      feedback:"The "+(d.index===0?"count":"total")+" was "+total+". Shape answer: "+answer.map(title).join(" → ")+".",
    };
  }
  const SEGMENTS = [63,6,91,79,102,109,125,7,127,111];
  const bits=n=>n.toString(2).split("1").length-1;
  const digitMoves=SEGMENTS.map(mask=>({
    same:range(10).filter(i=>bits(mask^SEGMENTS[i])===2&&bits(mask)===bits(SEGMENTS[i])),
    remove:range(10).filter(i=>bits(mask)-bits(SEGMENTS[i])===1&&(mask&SEGMENTS[i])===SEGMENTS[i]),
    add:range(10).filter(i=>bits(SEGMENTS[i])-bits(mask)===1&&(mask&SEGMENTS[i])===mask),
  }));
  function asEquation(digits,lengths,op) {
    const [a,b]=lengths;
    return [digits.slice(0,a).join(""),digits.slice(a,a+b).join(""),digits.slice(a+b).join("")]
      .map((part,i)=>i===0?part:i===1?op+" "+part:"= "+part).join(" ");
  }
  function equationIsTrue(digits,lengths,op) {
    const [a,b]=lengths;
    const left=Number(digits.slice(0,a).join(""));
    const right=Number(digits.slice(a,a+b).join(""));
    const total=Number(digits.slice(a+b).join(""));
    return (op==="+"?left+right:left-right)===total;
  }
  function moveOneStick(digits,lengths) {
    const starts=[0,lengths[0],lengths[0]+lengths[1]];
    const forbidsZero=new Set(starts.filter((_,i)=>lengths[i]>1));
    const result=new Map();
    function insert(next) {
      if ([...forbidsZero].some(i=>next[i]===0)) return;
      result.set(next.join(""),next);
    }
    for (const [i,digit] of digits.entries()) {
      const transitions=digitMoves[digit];
      for (const after of transitions.same) {
        const next=[...digits];next[i]=after;insert(next);
      }
      for (const after of transitions.remove) for (const [j,target] of digits.entries()) {
        if (i===j) continue;
        for (const enlarged of digitMoves[target].add) {
          const next=[...digits];next[i]=after;next[j]=enlarged;insert(next);
        }
      }
    }
    return [...result.values()];
  }
  function oneMove(d,rng) {
    if (d.index<3) {
      const cols=3,rows=d.index===0?2:3;
      const spots=rng.shuffle(range(rows*cols)).slice(0,d.index===0?3:d.index+3);
      const original=spots.map(cell=>({cell,shape:rng.pick(SHAPES),colour:rng.pick(COLOURS)}));
      const blanks=range(rows*cols).filter(cell=>!spots.includes(cell));
      const from=rng.pick(spots),to=rng.pick(blanks);
      const goal=original.map(tile=>tile.cell===from?{...tile,cell:to}:tile);
      const correct=[from,to];
      const wrong=spots.flatMap(a=>blanks.filter(b=>a!==from||b!==to).map(b=>[a,b]));
      const options=rng.shuffle([correct,...rng.shuffle(wrong).slice(0,3)]);
      const labels=options.map(([a,b])=>"Tile "+(a+1)+" → "+(b+1));
      const answer=LETTERS[options.indexOf(correct)];
      return {
        title:"One Move Puzzle",skill:"Visual logic",theme:"sun",
        intro:"Find the one move that makes the left board match the right board.",
        watchHint:"Move one piece to an empty tile.",question:"Which move matches the goal?",
        watchMs:8600+d.index*450,answerMs:11300+d.index*350,
        data:{mode:"tiles",rows,cols,original,goal,options,labels},
        fields:[single("move","Choose the move that matches the goal.",labels)],
        answers:{move:answer},feedback:"Move the piece from tile "+(from+1)+" to tile "+(to+1)+".",
      };
    }
    let puzzle;
    for (let attempt=0;attempt<150 && !puzzle;attempt++) {
      const a=d.index<5?rng.int(2,9):d.index<9?rng.int(12,57):rng.int(38,179);
      const b=d.index<5?rng.int(1,8):d.index<9?rng.int(7,36):rng.int(19,81);
      const op=d.index>=4&&a>b&&rng.int(0,1)===0?"−":"+";
      const total=op==="+"?a+b:a-b;
      const parts=[String(a),String(b),String(total)];
      const digits=parts.join("").split("").map(Number);
      const lengths=parts.map(p=>p.length);
      const falseEquations=rng.shuffle(moveOneStick(digits,lengths).filter(p=>!equationIsTrue(p,lengths,op)));
      for (const source of falseEquations) {
        const moves=moveOneStick(source,lengths);
        const correct=moves.filter(p=>equationIsTrue(p,lengths,op));
        if (correct.length===1&&moves.length>=4) {
          puzzle={source,lengths,op,correct:correct[0],moves};
          break;
        }
      }
    }
    if (!puzzle) throw new Error("A unique one-stick solution could not be generated.");
    const {source,lengths,op,correct,moves}=puzzle;
    const wrong=rng.shuffle(moves.filter(m=>m!==correct)).slice(0,3);
    const options=rng.shuffle([correct,...wrong]);
    const labels=options.map(parts=>asEquation(parts,lengths,op));
    const answer=LETTERS[options.indexOf(correct)];
    return {
      title:"One Move Puzzle",skill:"Matchstick logic",theme:"sun",
      intro:"Move one stick among the digits to make the equation true. Keep the operation and equals signs in place.",
      watchHint:"Find a one-stick move that makes the equation true.",question:"Which equation can you make?",
      watchMs:10300+d.index*540,answerMs:12000+d.index*400,
      data:{mode:"sticks",source:asEquation(source,lengths,op),labels,sourceDigits:source,lengths,op},
      fields:[single("move","Choose the true equation that one stick can make.",labels)],
      answers:{move:answer},feedback:"Moving one stick can make "+asEquation(correct,lengths,op)+".",
    };
  }
  const builders=[
    ["ink-colour",inkColour],["arrow-switch",arrowSwitch],["track-target",track],
    ["picture-memory",picture],["pattern-predictor",pattern],["rule-detective",rule],
    ["mirror-turn",spatial],["finish-line-logic",order],["pathfinder",maze],
    ["flash-maths",maths],["spot-the-change",difference],["double-challenge",dual],["one-move",oneMove],
  ];
  function buildLesson(levelCode,lessonId) {
    const level=levels.find(l=>l.code===levelCode);
    if (!level) throw new RangeError("Choose a MathPath level.");
    if (!["number","string"].includes(typeof lessonId)) throw new RangeError("Enter a lesson number or ID.");
    const lesson=String(lessonId).trim();
    if (!lesson || lesson.length>64 || /[\u0000-\u001f\u007f]/.test(lesson)) throw new RangeError("Use a lesson number or ID of 1–64 characters.");
    return {
      schema_version:VERSION,level:levelCode,lesson,
      challenges:builders.map(([kind,build],i)=>{
        const id="bs"+VERSION+":"+levelCode+":"+encodeURIComponent(lesson)+":"+kind;
        const c=build(level,random(id));
        const readyMs=Math.max(3150,Math.min(5400,quantise(c.intro.length*52)));
        const timeline=[["ready","Get ready",readyMs],["watch","Watch",c.watchMs]];
        if (!["rule-detective","one-move"].includes(kind)) timeline.push(["mask","Keep it in mind",1050]);
        if (c.solveMs) timeline.push(["solve","Work it out",c.solveMs]);
        timeline.push(["answer","Answer",c.answerMs],["done","Time’s up",1400]);
        let elapsed=0;
        const phases=timeline.map(([name,label,duration])=>{
          const start_ms=elapsed;
          elapsed+=quantise(duration);
          return {name,label,start_ms,end_ms:elapsed};
        });
        const {answers,feedback,watchMs,answerMs,solveMs,...publicData}=c;
        return {
          ...publicData,id,kind,index:i+1,level:levelCode,levelName:level.name,lesson,phases,duration_ms:elapsed,
          key:{fields:answers,feedback,max_points:c.fields.length},
        };
      }),
    };
  }
  function forPortal(set) {
    return {
      manifest:{...set,challenges:set.challenges.map(({key,...data})=>{
        const {start_ms,end_ms}=data.phases.find(p=>p.name==="answer");
        return {...data,response_window:{start_ms,end_ms}};
      })},
      answer_key:{schema_version:VERSION,level:set.level,lesson:set.lesson,challenges:Object.fromEntries(set.challenges.map(c=>[c.id,c.key]))},
    };
  }
  // Short-text answers (schema 4). The rule, in order:
  //  1. accents removed (NFKD, then every combining mark dropped);
  //  2. lower case;
  //  3. every character that is not a letter, digit or underscore becomes a
  //     space (so punctuation, hyphens and apostrophes count as spaces:
  //     "o'clock" = "o clock", "X-ray" = "x ray");
  //  4. runs of spaces become one space, and spaces at either end go;
  //  5. one leading "the ", "a " or "an " is dropped, if anything follows it.
  // A response matches if it equals any accepted answer after the same rule.
  // Singular and plural forms match only when both are listed. A response
  // that is a single character never scores, unless an accepted answer is
  // itself a single character (so the starting letter alone never scores).
  function normaliseText(value) {
    if (typeof value !== "string") return "";
    let text = value.normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase();
    // Typographic apostrophes and dashes to plain ones; an apostrophe inside a
    // word is removed (don't = dont); every other mark becomes a space.
    text = text.replace(/[\u2018\u2019\u201B\u02BC\u2032`\u00B4]/g, "'").replace(/[\u2010-\u2015\u2212]/g, "-");
    text = text.replace(/(?<=[\p{L}\p{N}])'(?=[\p{L}\p{N}])/gu, "");
    text = text.replace(/[^\p{L}\p{N}\s]/gu, " ").replace(/\s+/g, " ").trim();
    for (const article of ["the ", "a ", "an "]) {
      if (text.startsWith(article) && text.length > article.length) { text = text.slice(article.length); break; }
    }
    return text;
  }
  function textMatches(accepted, actual) {
    const given = normaliseText(actual);
    if (!given) return false;
    const answers = (Array.isArray(accepted) ? accepted : [accepted]).filter(v => typeof v === "string").map(normaliseText);
    if (given.length === 1 && answers.every(answer => answer.length > 1)) return false;
    return answers.includes(given);
  }
  function score(key,responses) {
    const textFields=new Set(key.text_fields||[]);
    return Object.entries(key.fields).reduce((points,[field,expected])=>{
      const actual=responses[field];
      const match=textFields.has(field)
        ?textMatches(expected,actual)
        :Array.isArray(expected)
        ?Array.isArray(actual)&&expected.length===actual.length&&expected.every((token,i)=>token===actual[i])
        :expected===actual;
      return points+Number(match);
    },0);
  }
  return {VERSION,levels,SHAPES,COLOURS,INKS,DIRECTIONS,LETTERS,buildLesson,forPortal,score,normaliseText,textMatches,transform,SEGMENTS,moveOneStick,equationIsTrue};
});
