// Lichttest frame: [step, fault, warning, clamp, pins, guard, part, power, V, A, lx, green, yellow, red, io].
// clamp, pins and guard are travel fractions for the drawing; all other fields are model values.
const code=n=>'F'+String(n).padStart(2,'0');
function message(n){const [level,de,en]=PAGE.faults[n];return [level,code(n)+' '+t([de,en])]}
function view(f){
 const [step,fault,warning,,,,,power,v,a,lux]=f;
 return {alarm:fault?message(fault):warning?message(warning):step===110?['alarm',run().verdict]:null,metrics:[
  [t(['Schritt','Step']),step+' '+t(PAGE.steps[step])],
  [t(['Spannung','Voltage']),num(v,2)+' V'],
  [t(['Strom','Current']),num(a,3)+' A'],
  [t(['Beleuchtungsstärke','Illuminance']),num(lux,0)+' lx'],
  [t(['Prüfspannung','Test power']),power?t(['\u25A0 EIN','\u25A0 ON']):t(['\u25A1 AUS','\u25A1 OFF'])]]}
}
function clock(i){return num((i+1)*PAGE.frameMs/1000,2)+' s'}
function paint(){
 const d=run().frames,i=Math.floor(pos),f=d[i],n=d[i+1]||f,q=f.slice(),r=run().reject;
 for(const j of [3,4,5])q[j]=f[j]+(n[j]-f[j])*(pos%1);
 bench(q,r===null?0:Math.max(0,Math.min(1,(pos-r)/14)))
}
function bench(f,drop){
 const [,fault,,clamp,pins,door,part,power,,,lux,g,y,r]=f;
 const {box:b,label:L,c,P}=rig(cv,closeView?440:730,closeView?218:448,closeView?.14:.37,closeView?.62:.48);
 c.translate(0,closeView?26:49);b(0,-83,0,410,40,205,C.dark);b(0,-43,0,420,9,212,C.light);
 for(let x of [-158,158]){b(x,-34,-76,14,177,14,C.light);b(x,-34,85,9,177,9,C.light)}
 b(0,138,-76,328,9,14,C.light);
 b(0,-34,-58,28,143,25,C.dark);
 b(0,88,-35,118,22,82,C.mid);
 b(0,58-35*pins,-4,20,40+35*pins,18,C.light);
 b(0,42-35*pins,0,112,16,36,C.dark);
 b(0,-34,0,242,16,96,C.mid);
 for(let s of [-1,1]){
  b(130*s,-18,0,39,39,50,C.mid);b((100-13*clamp)*s,-8,0,32+26*clamp,12,16,C.light);
  b((80-26*clamp)*s,-16,0,11,30,46,C.dark);
  b(36*s,33-32*pins,0,6,9-3*pins,7,C.pale)
 }
 b(-245,-83,20,95,98,110,C.light);b(-245,15,20,82,1,96,C.dark);
 L(-245,-25,78,'NOK',C.ink,16);
 if(part||drop>0&&drop<1){
  const x=-245*drop,h=-18+Math.sin(drop*Math.PI)*100-15*drop,lit=power&&lux>0;
  b(x,h,0,96,19,53,'#6E6E6E');
  for(const s of [-1,1])b(x+36*s,h+19,0,9,1,10,C.pale);
  if(lit){
   const [u,v]=P(x,h+24,14),glow=c.createRadialGradient(u,v,0,u,v,40+lux/20);
   glow.addColorStop(0,'#FFFFFF');glow.addColorStop(1,'#FFFFFF00');
   c.fillStyle=glow;c.fillRect(u-120,v-120,240,240)
  }
  for(let i of [-20,0,20])b(x+i,h+19,13,13,6,13,lit?'#FFFFFF':'#A0A0A0')
 }
 b(0,-34+door*117,88,314,162,3,'#FFFFFF',.3);b(0,-31+door*117,88,314,6,5,C.mid);
 b(0,-25+door*117,92,55,7,9,C.dark);
 b(198,-34,-55,9,94,9,C.dark);
 [[g,C.green,'GN'],[y,C.warn,'YE'],[r,C.alarm,'RD']].forEach(([on,col,s],k)=>{
  b(198,60+k*24,-55,25,22,25,on?col:C.mid);L(250,64+k*24,-55,(on?'\u25A0 ':'\u25A1 ')+s,C.ink,12)
 });
 if(fault)L(-230,82,0,code(fault),C.alarm,23);
 L(160,-56,107,run().variant,'#FFFFFF',14)
}
