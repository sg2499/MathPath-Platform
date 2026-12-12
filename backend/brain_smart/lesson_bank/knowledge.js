(function(root,factory){
  const data=factory();
  if(typeof module==="object"&&module.exports)module.exports=data;
  else root.BrainSmartKnowledge=data;
})(globalThis,function(){
  "use strict";
  // Each question lists its correct answer first. The worksheet builder shuffles the four choices.
  const p=(name,emoji)=>({name,emoji});
  const q=(prompt,choices,feedback,clues=[],symbol="")=>({prompt,choices,feedback,clues,symbol});
  const planet={
    earth:p("Earth","🌍"), mars:p("Mars","🔴"), sun:p("Sun","☀️"), moon:p("Moon","🌙"),
    saturn:p("Saturn","🪐"), jupiter:p("Jupiter","🟠"), venus:p("Venus","🟡"), mercury:p("Mercury","⚪")
  };
  const animals={
    turtle:p("Sea turtle","🐢"), camel:p("Camel","🐪"), lion:p("Lion","🦁"), frog:p("Frog","🐸"),
    elephant:p("Elephant","🐘"), giraffe:p("Giraffe","🦒"), rabbit:p("Rabbit","🐇"), zebra:p("Zebra","🦓"),
    tiger:p("Tiger","🐅"), duck:p("Duck","🦆"), bee:p("Bee","🐝"), peacock:p("Peacock","🦚"),
  };
  const banks={
    "animal-homes":{
      title:"Animal Homes",mode:"picture",symbol:"🐾",
      items:[
        q("Who lives in the ocean?",[animals.turtle,animals.camel,animals.giraffe,animals.zebra],"Sea turtles spend most of their lives at sea.",[],"🌊"),
        q("Who is suited to a desert?",[animals.camel,animals.duck,animals.turtle,animals.frog],"Camels are adapted to dry deserts.",[],"🏜️"),
        q("Who starts as a tadpole?",[animals.frog,animals.lion,animals.elephant,animals.rabbit],"Many frogs start life as tadpoles in water.",[],"💧"),
        q("Which has webbed feet for swimming?",[animals.duck,animals.zebra,animals.camel,animals.giraffe],"A duck has webbed feet that help it swim.",[],"💦"),
      ],
    },
    "animal-clues":{
      title:"Who Am I?",mode:"reveal",symbol:"🔎",
      items:[
        q("Which animal fits the clues?",[animals.elephant,animals.lion,animals.camel,animals.zebra],"An elephant has a long trunk and large ears.",["A long trunk","Big ears"]),
        q("Which animal fits the clues?",[animals.giraffe,animals.rabbit,animals.elephant,animals.lion],"A giraffe has a long neck and often eats leaves from tall trees.",["A very long neck","Eats leaves from tall trees"]),
        q("Which animal fits the clues?",[animals.bee,animals.duck,animals.frog,animals.turtle],"Bees visit flowers and help carry pollen between them.",["Visits flowers","Carries pollen"]),
        q("Which animal fits the clues?",[animals.zebra,animals.lion,animals.giraffe,animals.rabbit],"A zebra has black and white stripes and hooves.",["Black and white stripes","Hooves"]),
      ],
    },
    "everyday-world":{
      title:"Everyday Objects",mode:"picture",symbol:"🧺",
      items:[
        q("Which tool measures temperature?",[p("Thermometer","🌡️"),p("Ruler","📏"),p("Clock","🕰️"),p("Scissors","✂️")],"A thermometer measures temperature."),
        q("What helps us see in darkness?",[p("Torch","🔦"),p("Comb","🪮"),p("Ruler","📏"),p("Spoon","🥄")],"A torch gives out light."),
        q("Which tool cuts paper?",[p("Scissors","✂️"),p("Pencil","✏️"),p("Spoon","🥄"),p("Clock","🕰️")],"Scissors have blades that cut paper."),
        q("Which shows the time of day?",[p("Clock","🕰️"),p("Map","🗺️"),p("Cup","☕"),p("Torch","🔦")],"A clock shows the time of day."),
      ],
    },
    "weather-watch":{
      title:"Weather Watch",mode:"apply",symbol:"🌦️",
      items:[
        q("What makes a puddle smaller?",["Water evaporating","A stone sinking","A leaf floating","A cloud moving"],"Water can evaporate into the air, making a puddle smaller.",["The day is warm.","The rain has stopped."]),
        q("Which is frozen water?",[p("Ice","🧊"),p("Rain","🌧️"),p("Steam","♨️"),p("Sand","🏜️")],"Ice is water in its solid state."),
        q("Which comes from clouds?",[p("Rain","🌧️"),p("River sand","🏜️"),p("Sea salt","🧂"),p("Tree bark","🌳")],"Rain is liquid water that falls from clouds."),
        q("What do we use to measure rain?",["Rain gauge","Clock","Compass","Ruler alone"],"A rain gauge collects rain so we can measure how much fell."),
      ],
    },
    "sky-explorer":{
      title:"Sky Explorer",mode:"picture",symbol:"🌌",
      items:[
        q("Which is the star closest to Earth?",[planet.sun,planet.moon,planet.mars,planet.saturn],"The Sun is our nearest star."),
        q("Which is our home planet?",[planet.earth,planet.mars,planet.saturn,planet.jupiter],"Earth is the planet we live on."),
        q("What travels around Earth?",[planet.moon,planet.sun,planet.venus,planet.mars],"The Moon is Earth’s natural satellite."),
        q("Which gives Earth daylight?",[planet.sun,planet.moon,planet.mars,planet.earth],"The Sun provides the light we see during the day."),
      ],
    },
    "india-symbols":{
      title:"India Symbols",mode:"reveal",symbol:"🇮🇳",
      items:[
        q("Which is India’s national animal?",[animals.tiger,animals.lion,animals.elephant,animals.giraffe],"The tiger is India’s national animal.",["Look for a big cat with stripes."]),
        q("Which is India’s national bird?",[animals.peacock,animals.duck,p("Owl","🦉"),p("Parrot","🦜")],"The Indian peacock is India’s national bird.",["The male has a large fan of tail feathers."]),
        q("What colour is the Ashoka Chakra?",["Navy blue","Red","Saffron","Green"],"The wheel in the middle of India’s flag is navy blue.",["Think of the wheel in the white band."]),
        q("How many spokes are on the flag’s wheel?",["24","12","16","32"],"The Ashoka Chakra on India’s flag has 24 spokes."),
      ],
    },
    "planet-riddle":{
      title:"Planet Riddle",mode:"reveal",symbol:"🚀",
      items:[
        q("Which planet am I?",[planet.mars,planet.venus,planet.earth,planet.mercury],"Mars is often called the Red Planet.",["I am the fourth planet from the Sun.","I am called the Red Planet."]),
        q("Which planet am I?",[planet.jupiter,planet.mars,planet.earth,planet.saturn],"Jupiter is the largest planet in our solar system.",["I am a gas giant.","I am the largest planet."]),
        q("Which planet am I?",[planet.mercury,planet.mars,planet.venus,planet.earth],"Mercury orbits closest to the Sun.",["I am a rocky planet.","I orbit closest to the Sun."]),
        q("Which planet am I?",[planet.venus,planet.mercury,planet.mars,planet.earth],"Venus is the hottest planet because its thick atmosphere traps heat.",["I am second from the Sun.","I am the hottest planet."]),
      ],
    },
    "water-cycle":{
      title:"Water Cycle Lab",mode:"apply",symbol:"💧",
      items:[
        q("What happens as a puddle dries?",["Evaporation","Freezing","Rainfall","Melting"],"During evaporation, liquid water changes into water vapour.",["Liquid water enters the air."]),
        q("Which process makes cloud droplets?",["Condensation","Evaporation","Melting","Runoff"],"Cooling water vapour can condense into liquid droplets.",["Water vapour cools in the air."]),
        q("What falls as precipitation?",["Rain","Water vapour rising","A river flowing","Dew forming"],"Rain is one form of precipitation.",["Choose water falling from clouds."]),
        q("What is runoff?",["Water flowing over land","Ice turning to water","Vapour forming droplets","Ocean water evaporating"],"Runoff is water flowing across the land surface.",["Rain falls faster than the ground absorbs it."]),
      ],
    },
    "india-landmarks":{
      title:"India Landmarks",mode:"pair",symbol:"🏛️",
      items:[
        q("Complete the landmark pair.",["Agra","Mumbai","Jaipur","Chennai"],"The Taj Mahal is in Agra, Uttar Pradesh.",["Taj Mahal belongs with which city?"]),
        q("Complete the landmark pair.",["Odisha","Gujarat","Assam","Punjab"],"The Sun Temple at Konark is in Odisha.",["Konark Sun Temple belongs with which state?"]),
        q("Complete the landmark pair.",["Delhi","Kolkata","Bhopal","Hyderabad"],"Qutb Minar is in Delhi.",["Qutb Minar belongs with which city?"]),
        q("Complete the landmark pair.",["Madhya Pradesh","Kerala","Odisha","Sikkim"],"The Buddhist monuments at Sanchi are in Madhya Pradesh.",["Sanchi belongs with which state?"]),
      ],
    },
    "heritage-detective":{
      title:"Heritage Detective",mode:"reveal",symbol:"🏛️",
      items:[
        q("Which site fits the clues?",["Taj Mahal","Sanchi","Konark Sun Temple","Qutb Minar"],"The Taj Mahal is the white-marble mausoleum in Agra.",["White marble","On the Yamuna in Agra"]),
        q("Which site fits the clues?",["Konark Sun Temple","Taj Mahal","Qutb Minar","Sanchi"],"The Sun Temple at Konark is a UNESCO site in Odisha.",["A sun temple","In Odisha"]),
        q("Which site fits the clues?",["Sanchi","Taj Mahal","Konark Sun Temple","Qutb Minar"],"The Buddhist monuments at Sanchi include stupas.",["Buddhist stupas","Near Bhopal"]),
        q("Which site fits the clues?",["Qutb Minar","Konark Sun Temple","Taj Mahal","Sanchi"],"Qutb Minar is part of a historic complex in Delhi.",["A tall minaret","In Delhi"]),
      ],
    },
    "space-fact-check":{
      title:"Space Fact Check",mode:"claims",symbol:"🔭",
      items:[
        q("Which space claim needs correcting?",["Mars is a star.","Earth orbits the Sun.","Jupiter is a planet.","The Moon orbits Earth."],"Mars is a planet."),
        q("Which space claim needs correcting?",["Earth is the largest planet.","Mercury is closest to the Sun.","Venus is hotter than Mercury.","Mars is farther out than Earth."],"Jupiter is the largest planet in our solar system."),
        q("Which space claim needs correcting?",["The Sun orbits Earth each day.","Earth spins on its axis.","The Moon is a natural satellite.","Saturn orbits the Sun."],"Earth’s spin makes the Sun appear to move across our sky each day."),
        q("Which space claim needs correcting?",["The Moon makes its own visible light.","The Moon reflects sunlight.","Earth has one natural moon.","The Sun is a star."],"We see the Moon mainly by sunlight it reflects."),
      ],
    },
    "ocean-map":{
      title:"Ocean Map Clues",mode:"pair",symbol:"🌊",
      items:[
        q("Which ocean covers the most area?",["Pacific","Atlantic","Indian","Arctic"],"The Pacific is the largest ocean basin.",["Imagine comparing all the major ocean basins on a globe."]),
        q("Which ocean is the smallest by area?",["Arctic","Pacific","Indian","Atlantic"],"The Arctic is the smallest of the five named ocean regions."),
        q("Which ocean lies south of India?",["Indian","Arctic","Atlantic","Pacific"],"The Indian Ocean lies south of India."),
        q("Which order goes largest to smallest?",["Pacific, Atlantic, Indian","Indian, Pacific, Atlantic","Atlantic, Indian, Pacific","Atlantic, Pacific, Indian"],"Of those three, the Pacific is largest, then the Atlantic, then the Indian."),
      ],
    },
    "earth-clock":{
      title:"Earth’s Clock",mode:"apply",symbol:"🌍",
      items:[
        q("Which motion makes day and night?",["Earth rotating","Earth orbiting yearly","The Moon orbiting","Clouds moving"],"Earth’s rotation turns places towards and away from the Sun.",["A town moves from sunlight into darkness."]),
        q("What takes roughly one year?",["Earth orbiting the Sun","Earth spinning once","A sunrise to the next","The Moon orbiting Earth once"],"Earth takes about 365.25 days to orbit the Sun."),
        q("Why can the Moon appear bright?",["It reflects sunlight.","It burns like a star.","It reflects city lights.","It shines from its own heat."],"Sunlight reflected from the Moon makes it visible."),
        q("What mainly causes the seasons?",["Earth’s tilted axis","The Moon’s phases","Clouds around Earth","Earth spinning once per day"],"The tilt of Earth’s axis changes the sunlight each hemisphere receives over the year."),
      ],
    },
    "cricket-calls":{
      title:"Cricket Umpire",mode:"apply",symbol:"🏏",
      items:[
        q("What is the boundary allowance?",["Six runs","Four runs","One run","Two runs"],"A ball struck by the bat that first lands beyond the boundary scores a boundary six.",["The batter hits the ball.","It first lands beyond the boundary."]),
        q("How many valid balls complete an over?",["6","4","8","10"],"An over consists of six valid deliveries.",["Count valid deliveries under the Laws of Cricket."]),
        q("Which ball normally counts in the over?",["A fair delivery","A wide","A no-ball","A ball never delivered"],"A fair delivery normally counts. A wide or no-ball does not count as a valid ball in the over."),
        q("What is the boundary allowance?",["Four runs","Six runs","Three runs","One run"],"A struck ball that bounces inside the field before reaching the boundary scores a boundary four.",["The batter hits it.","It bounces inside the field, then crosses the rope."]),
      ],
    },
    "science-evidence":{
      title:"Science Evidence",mode:"apply",symbol:"🔬",
      items:[
        q("Which observation best supports evaporation?",["Water level falls in an open cup.","Ice floats in water.","A stone sinks in a cup.","A cup gets a new label."],"An open cup losing liquid water can show evaporation when spills are ruled out.",["Two identical cups have equal water.","The covered cup keeps its water level."]),
        q("Which observation supports condensation?",["Drops form outside a cold glass.","Ice melts in a bowl.","Water runs downhill.","Salt dissolves in water."],"Water vapour can condense into droplets on a cold surface."),
        q("Which model best shows day and night?",["A globe turning beside a lamp","A globe sitting beside a ruler","Two lamps facing each other","A ruler circling a cup"],"A rotating globe next to a lamp shows different places moving into and out of light."),
        q("Which clue explains a Moon phase?",["We see different amounts of its lit half.","The Moon makes changing light.","Earth’s clouds colour the Moon.","The Moon stops rotating."],"As the Moon orbits Earth, the amount of its sunlit half visible to us changes."),
      ],
    },
    "which-source":{
      title:"Source Check",mode:"claims",symbol:"📚",
      items:[
        q("Which source best verifies a monument’s location?",["UNESCO’s entry for the monument","An anonymous forwarded message","A friend’s guess","A shop poster with no address"],"A dated, identifiable heritage listing is a direct source for the monument’s location."),
        q("Which source best verifies a planet fact?",["NASA’s planet fact page","A poll of friends","A picture without a caption","An uncredited comment"],"NASA’s planet fact page identifies the source of the planet information."),
        q("Which source best verifies a cricket rule?",["The official Laws of Cricket","A celebration video","A slogan on a cap","An undated fan comment"],"The Laws of Cricket are a primary source for the rules."),
        q("Which source best verifies India’s flag design?",["India’s national portal","A game’s flag icon","A drawing from memory","A rumour on a chat"],"India’s national portal describes the national flag and its design."),
      ],
    },
    "fact-pair":{
      title:"Fact Pairing",mode:"pair",symbol:"🧩",
      items:[
        q("Which pair is correctly matched?",["Mercury and closest to the Sun","Mars and largest planet","Earth and smallest planet","Saturn and closest to the Sun"],"Mercury is the closest planet to the Sun."),
        q("Which pair is correctly matched?",["Pacific and largest ocean basin","Arctic and largest ocean basin","Indian and smallest ocean","Atlantic and smallest ocean"],"The Pacific is the largest ocean basin."),
        q("Which pair is correctly matched?",["Condensation and cloud droplets","Evaporation and ice forming","Runoff and vapour rising","Freezing and ice melting"],"Cloud droplets can form when water vapour condenses."),
        q("Which pair is correctly matched?",["Sanchi and Buddhist monuments","Taj Mahal and Delhi","Qutb Minar and Odisha","Konark Sun Temple and Assam"],"Sanchi is known for its Buddhist monuments."),
      ],
    },
    "planet-order":{
      title:"Planet Line-Up",mode:"pair",symbol:"🪐",
      items:[
        q("Which order moves away from the Sun?",["Mercury, Venus, Earth","Earth, Mercury, Venus","Venus, Earth, Mercury","Mercury, Earth, Venus"],"The first three planets from the Sun are Mercury, Venus and Earth."),
        q("Which is one orbit farther out than Earth?",[planet.mars,planet.venus,planet.mercury,planet.saturn],"Mars is the next planet outward from Earth."),
        q("Which is between Mars and Saturn?",[planet.jupiter,planet.earth,planet.venus,planet.mercury],"Jupiter’s orbit lies between Mars and Saturn."),
        q("Which is closer to the Sun than Earth?",[planet.venus,planet.mars,planet.jupiter,planet.saturn],"Venus is the second planet from the Sun and Earth is the third."),
      ],
    },
    "weather-order":{
      title:"Weather Sequence",mode:"pair",symbol:"☁️",
      items:[
        q("Which sequence forms rain from surface water?",["Evaporate, condense, fall","Fall, freeze, evaporate","Condense, melt, rise","Freeze, fall, condense"],"Water can evaporate, condense into droplets, and return as rain."),
        q("Which happens when ice warms above freezing?",["It melts into liquid water.","It becomes sand.","It turns straight into a cloud.","It grows new ice crystals."],"Warming ice above its melting point changes it to liquid water."),
        q("Which process returns water from clouds to land?",["Precipitation","Evaporation","Transpiration","Infiltration"],"Precipitation carries water from clouds back to the ground."),
        q("Which process moves water into the ground?",["Infiltration","Condensation","Evaporation","Freezing"],"Infiltration is water entering the soil."),
      ],
    },
    "nature-matches":{
      title:"Nature Match",mode:"pair",symbol:"🌿",
      items:[
        q("Which animal and feature go together?",["Duck and webbed feet","Elephant and feathers","Frog and fur","Tiger and wings"],"A duck’s webbed feet help it swim."),
        q("Which animal and feature go together?",["Zebra and stripes","Giraffe and trunk","Duck and hooves","Camel and webbed feet"],"A zebra has a striped coat."),
        q("Which animal and feature go together?",["Elephant and trunk","Tiger and feathers","Frog and scales","Lion and webbed feet"],"An elephant’s trunk is a long, flexible nose and upper lip."),
        q("Which animal and feature go together?",["Giraffe and long neck","Bee and hooves","Rabbit and wings","Turtle and feathers"],"A giraffe’s long neck lets it reach high leaves."),
      ],
    },
  };
  return banks;
});
