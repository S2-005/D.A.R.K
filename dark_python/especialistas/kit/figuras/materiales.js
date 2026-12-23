// Materiales y utilidades genéricas para figuras 3D. No conoce ninguna figura concreta.
// La página crea M con crearMateriales(...) y se lo pasa a crearFigura({THREE, escena, renderer, camara, M}).

const RUIDO_GLSL = `
vec3 mod289(vec3 x){return x-floor(x*(1.0/289.0))*289.0;}
vec4 mod289(vec4 x){return x-floor(x*(1.0/289.0))*289.0;}
vec4 permute(vec4 x){return mod289(((x*34.0)+1.0)*x);}
vec4 taylorInvSqrt(vec4 r){return 1.79284291400159-0.85373472095314*r;}
float snoise(vec3 v){
  const vec2 C=vec2(1.0/6.0,1.0/3.0);
  const vec4 D=vec4(0.0,0.5,1.0,2.0);
  vec3 i=floor(v+dot(v,C.yyy));
  vec3 x0=v-i+dot(i,C.xxx);
  vec3 g=step(x0.yzx,x0.xyz);
  vec3 l=1.0-g;
  vec3 i1=min(g.xyz,l.zxy);
  vec3 i2=max(g.xyz,l.zxy);
  vec3 x1=x0-i1+C.xxx;
  vec3 x2=x0-i2+C.yyy;
  vec3 x3=x0-D.yyy;
  i=mod289(i);
  vec4 p=permute(permute(permute(i.z+vec4(0.0,i1.z,i2.z,1.0))+i.y+vec4(0.0,i1.y,i2.y,1.0))+i.x+vec4(0.0,i1.x,i2.x,1.0));
  float n_=0.142857142857;
  vec3 ns=n_*D.wyz-D.xzx;
  vec4 j=p-49.0*floor(p*ns.z*ns.z);
  vec4 x_=floor(j*ns.z);
  vec4 y_=floor(j-7.0*x_);
  vec4 x=x_*ns.x+ns.yyyy;
  vec4 y=y_*ns.x+ns.yyyy;
  vec4 h=1.0-abs(x)-abs(y);
  vec4 b0=vec4(x.xy,y.xy);
  vec4 b1=vec4(x.zw,y.zw);
  vec4 s0=floor(b0)*2.0+1.0;
  vec4 s1=floor(b1)*2.0+1.0;
  vec4 sh=-step(h,vec4(0.0));
  vec4 a0=b0.xzyw+s0.xzyw*sh.xxyy;
  vec4 a1=b1.xzyw+s1.xzyw*sh.zzww;
  vec3 p0=vec3(a0.xy,h.x);
  vec3 p1=vec3(a0.zw,h.y);
  vec3 p2=vec3(a1.xy,h.z);
  vec3 p3=vec3(a1.zw,h.w);
  vec4 norm=taylorInvSqrt(vec4(dot(p0,p0),dot(p1,p1),dot(p2,p2),dot(p3,p3)));
  p0*=norm.x;p1*=norm.y;p2*=norm.z;p3*=norm.w;
  vec4 m=max(0.6-vec4(dot(x0,x0),dot(x1,x1),dot(x2,x2),dot(x3,x3)),0.0);
  m=m*m;
  return 42.0*dot(m*m,vec4(dot(p0,x0),dot(p1,x1),dot(p2,x2),dot(p3,x3)));
}
float fbm(vec3 p){
  float a=0.5,s=0.0;
  for(int i=0;i<5;i++){s+=a*snoise(p);p=p*2.0+vec3(17.0);a*=0.5;}
  return s;
}
`;

// Estudio de fotografía imaginario: lo que reflejan el metal y el vidrio, sin depender de las luces ni del entorno de
// la página. `d` va en espacio de cámara (x derecha, y arriba, z hacia quien mira); `r` = rugosidad (0 espejo, 1 mate).
const ESTUDIO_GLSL = `
float ventana(float v, float a, float b, float s){return smoothstep(a-s,a+s,v)*(1.0-smoothstep(b-s,b+s,v));}
vec3 estudio(vec3 d, float r){
  float s=0.04+0.5*r;
  vec3 c=mix(vec3(0.035,0.032,0.03),vec3(0.16,0.2,0.27),smoothstep(-0.7,0.9,d.y));       // suelo oscuro, techo frío
  c+=vec3(2.9,2.75,2.5)*ventana(d.y,0.42,0.86,s)*ventana(d.x,-0.75,0.15,s)/(1.0+2.0*r);  // panel principal, arriba a la izquierda
  c+=vec3(0.75,1.05,1.5)*ventana(d.x,0.66,0.86,s)*ventana(d.y,-0.6,0.6,s)/(1.0+2.0*r);   // tira fría a la derecha
  c+=vec3(1.1,0.62,0.28)*ventana(d.y,-0.62,-0.34,s)*ventana(d.x,-0.8,0.5,s)/(1.0+2.0*r); // rebote cálido desde abajo
  c+=vec3(0.22)*ventana(d.y,-0.05,0.1,s);                                                // línea de horizonte
  c+=vec3(0.42,0.41,0.4)*smoothstep(0.55,1.0,d.z)*(0.75+0.6*d.y-0.35*d.x);                // relleno suave desde la cámara
  return c;
}
`;

// `grupo` (opcional): el THREE.Group que contiene la figura cuando la página aloja varias en una misma escena. Las
// coordenadas que la figura da a M.distorsion son locales a ese grupo; la lente guarda el grupo para que la
// página la lleve al mundo (centro.applyMatrix4(grupo.matrixWorld)) y la desactive si el grupo está oculto.
export function crearMateriales({ THREE, camara, renderer, lentes, grupo = null }) {
  const materialesPuntos = [];
  const aV3 = (p) => (p && p.isVector3 ? p.clone() : new THREE.Vector3(...(p || [0, 0, 0])));

  const escalaPuntos = () => renderer.domElement.height * 0.5 / Math.tan((camara.fov * Math.PI / 180) / 2);
  // Tras cambiar el tamaño del lienzo: los puntos conservan su tamaño relativo a la pantalla.
  function reescalar() {
    const e = escalaPuntos();
    for (const m of materialesPuntos) m.uniforms.uEscala.value = e;
  }

  function particulas({ posiciones, colores, tamano = 0.05 }) {
    const pos = Float32Array.from(posiciones);
    const n = pos.length / 3;
    const col = new Float32Array(n * 3);
    for (let i = 0; i < n * 3; i++) col[i] = colores && colores.length ? colores[i % colores.length] : 1;
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    g.setAttribute("aColor", new THREE.BufferAttribute(col, 3));
    const escala = escalaPuntos();
    const mat = new THREE.ShaderMaterial({
      uniforms: { uTamano: { value: tamano }, uEscala: { value: escala } },
      vertexShader: `attribute vec3 aColor; uniform float uTamano; uniform float uEscala; varying vec3 vC;
        void main(){ vC=aColor; vec4 mv=modelViewMatrix*vec4(position,1.0);
          gl_PointSize=uTamano*uEscala/max(-mv.z,0.1); gl_Position=projectionMatrix*mv; }`,
      fragmentShader: `varying vec3 vC;
        void main(){ float d=length(gl_PointCoord-0.5)*2.0; float a=1.0-smoothstep(0.0,1.0,d); a*=a;
          gl_FragColor=vec4(vC,a); }`,
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    });
    materialesPuntos.push(mat);
    const pts = new THREE.Points(g, mat);
    pts.frustumCulled = false;
    return pts;
  }

  function brilloBorde({ color = 0x66aaff, intensidad = 2.5, opacidad = 1 } = {}) {
    return new THREE.ShaderMaterial({
      uniforms: { uColor: { value: new THREE.Color(color) }, uExp: { value: intensidad }, uOp: { value: opacidad } },
      vertexShader: `varying vec3 vN; varying vec3 vV;
        void main(){ vN=normalize(normalMatrix*normal); vec4 mv=modelViewMatrix*vec4(position,1.0);
          vV=-mv.xyz; gl_Position=projectionMatrix*mv; }`,
      fragmentShader: `uniform vec3 uColor; uniform float uExp; uniform float uOp; varying vec3 vN; varying vec3 vV;
        void main(){ float f=pow(1.0-abs(dot(normalize(vN),normalize(vV))),uExp);
          gl_FragColor=vec4(uColor,clamp(f*uOp,0.0,1.0)); }`,
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    });
  }

  const VERTEX_ESTUDIO = `
    varying vec3 vP; varying vec3 vNo; varying vec3 vN; varying vec3 vV; varying vec3 vCol;
    void main(){ vP=position; vNo=normal; vCol=vec3(1.0);
      #ifdef USE_COLOR
        vCol=color;
      #endif
      #ifdef USE_INSTANCING
        vP=(instanceMatrix*vec4(position,1.0)).xyz; vNo=normalize(mat3(instanceMatrix)*normal);
      #endif
      vN=normalMatrix*vNo; vec4 mv=modelViewMatrix*vec4(vP,1.0); vV=-mv.xyz; gl_Position=projectionMatrix*mv; }`;

  // Metal pulido con reflejos de estudio. `rugosidad` 0-1; `cepillado` 0-1 marca surcos concéntricos alrededor del
  // eje z local (torneado); `patina` 0-1 oscurece y ensucia a manchas.
  function metal({ color = 0xb9c0c6, rugosidad = 0.25, cepillado = 0, patina = 0.25 } = {}) {
    return new THREE.ShaderMaterial({
      uniforms: { uColor: { value: new THREE.Color(color) }, uRug: { value: rugosidad },
                  uCep: { value: cepillado }, uPat: { value: patina } },
      vertexShader: VERTEX_ESTUDIO, side: THREE.DoubleSide,
      fragmentShader: `${RUIDO_GLSL}${ESTUDIO_GLSL}
        uniform vec3 uColor; uniform float uRug; uniform float uCep; uniform float uPat;
        uniform mat3 normalMatrix;
        varying vec3 vP; varying vec3 vNo; varying vec3 vN; varying vec3 vV;
        void main(){
          float r=length(vP.xy);
          float mancha=0.5+0.5*snoise(vP*2.3+3.0), grano=snoise(vP*21.0);
          float surco=snoise(vec3(r*46.0,1.7,0.0))+0.5*snoise(vec3(r*110.0,7.0,0.0));
          vec3 radial=vec3(vP.xy/max(r,1e-3),0.0);
          vec3 n=normalize(vN+normalMatrix*(radial*surco*0.11*uCep*smoothstep(0.7,0.95,abs(normalize(vNo).z))));
          vec3 v=normalize(vV); if(dot(n,v)<0.0) n=-n;
          float rug=clamp(uRug+0.22*uPat*mancha+0.05*grano*uPat,0.02,1.0);
          float f=pow(1.0-max(dot(n,v),0.0),5.0);
          vec3 tinte=mix(uColor,vec3(1.0),f*0.8);
          float sucio=1.0-uPat*(0.55*smoothstep(0.35,0.9,mancha)+0.12*grano);
          vec3 luz=estudio(reflect(-v,n),rug)+0.35*estudio(n,1.0);
          // Torneado: los surcos abren el reflejo de la luz en dos abanicos que giran al mover la pieza o la cámara.
          vec3 t=normalize(normalMatrix*vec3(-radial.y,radial.x,0.0)+1e-5), h=normalize(normalize(vec3(-0.45,0.75,0.5))+v);
          float th=dot(t,h), abanico=pow(max(1.0-th*th,0.0),26.0)*smoothstep(0.7,0.95,abs(normalize(vNo).z));
          luz+=vec3(1.5,1.42,1.3)*uCep*abanico*(0.75+0.25*surco);
          gl_FragColor=vec4(tinte*luz*sucio,1.0);
        }`,
    });
  }

  // Todo lo que no es metal ni vidrio (plástico, cerámica, cuero, madera, roca), con la misma luz de estudio.
  // `rugosidad` 0 esmaltado - 1 mate; `grano` 0-1 da textura en relieve y `escala` su finura; con `colores: true`
  // multiplica por el color de cada vértice (atributo `color`).
  function solido({ color = 0xffffff, rugosidad = 0.5, grano = 0, escala = 30, colores = false } = {}) {
    return new THREE.ShaderMaterial({
      uniforms: { uColor: { value: new THREE.Color(color) }, uRug: { value: rugosidad },
                  uGrano: { value: grano }, uEsc: { value: escala } },
      vertexShader: VERTEX_ESTUDIO, vertexColors: colores, side: THREE.DoubleSide,
      fragmentShader: `${RUIDO_GLSL}${ESTUDIO_GLSL}
        uniform vec3 uColor; uniform float uRug; uniform float uGrano; uniform float uEsc;
        uniform mat3 normalMatrix;
        varying vec3 vP; varying vec3 vNo; varying vec3 vN; varying vec3 vV; varying vec3 vCol;
        void main(){
          vec3 n=normalize(vN), v=normalize(vV); if(dot(n,v)<0.0) n=-n;
          float hueco=0.0;
          if(uGrano>0.0){ vec3 q=vP*uEsc; vec3 g=vec3(snoise(q),snoise(q+17.0),snoise(q+31.0));
            n=normalize(n+normalMatrix*g*0.4*uGrano); hueco=0.3*uGrano*g.x; }
          float dif=max((dot(n,normalize(vec3(-0.45,0.75,0.5)))+0.25)/1.25,0.0);
          vec3 luz=vec3(1.55,1.48,1.38)*dif+vec3(0.26,0.3,0.38)*(0.55+0.45*n.y)+vec3(0.3,0.17,0.08)*max(-n.y,0.0)
                  +vec3(0.4,0.55,0.8)*pow(max(dot(n,normalize(vec3(0.9,0.1,-0.25))),0.0),1.5);
          float f=0.045+0.955*pow(1.0-max(dot(n,v),0.0),5.0)*(1.0-0.8*uRug);
          gl_FragColor=vec4(uColor*vCol*luz*(1.0+hueco)+estudio(reflect(-v,n),uRug)*f,1.0);
        }`,
    });
  }

  // Madera barnizada con anillos y poros. `eje` es la dirección de la veta en la geometría: hornea la posición de cada
  // pieza en su geometría (translate) y así ninguna repite el dibujo de otra.
  function madera({ color = 0x8a4f2a, oscuro = 0x3a1a0a, eje = [0, 1, 0], barniz = 0.35 } = {}) {
    return new THREE.ShaderMaterial({
      uniforms: { uColor: { value: new THREE.Color(color) }, uOscuro: { value: new THREE.Color(oscuro) },
                  uEje: { value: new THREE.Vector3(...eje) }, uBarniz: { value: barniz } },
      vertexShader: VERTEX_ESTUDIO, side: THREE.DoubleSide,
      fragmentShader: `${RUIDO_GLSL}${ESTUDIO_GLSL}
        uniform vec3 uColor; uniform vec3 uOscuro; uniform vec3 uEje; uniform float uBarniz;
        varying vec3 vP; varying vec3 vNo; varying vec3 vN; varying vec3 vV;
        void main(){
          vec3 n=normalize(vN), v=normalize(vV); if(dot(n,v)<0.0) n=-n;
          float largo=dot(vP,uEje); vec3 q=vP-uEje*largo;
          q+=0.12*vec3(snoise(vec3(q*1.4+largo*0.35)),snoise(vec3(q*1.4+largo*0.35+9.0)),snoise(vec3(q*1.4+largo*0.35+21.0)));
          float anillo=0.5+0.5*sin(length(q-vec3(0.37,0.21,0.53))*44.0+1.6*snoise(q*2.0+uEje*largo*0.4));
          float poro=smoothstep(0.35,0.8,snoise(q*38.0+uEje*largo*1.6)), mancha=snoise(vP*0.9+4.0);
          vec3 c=mix(uColor,uOscuro,0.5*pow(anillo,2.2)+0.35*poro)*(1.0+0.16*mancha);
          float dif=max((dot(n,normalize(vec3(-0.45,0.75,0.5)))+0.25)/1.25,0.0);
          vec3 luz=vec3(1.75,1.62,1.45)*dif+vec3(0.28,0.3,0.36)*(0.55+0.45*n.y)+vec3(0.34,0.2,0.1)*max(-n.y,0.0)
                  +vec3(0.4,0.5,0.7)*pow(max(dot(n,normalize(vec3(0.9,0.1,-0.25))),0.0),1.5);
          float f=0.04+0.96*pow(1.0-max(dot(n,v),0.0),5.0);
          gl_FragColor=vec4(c*luz+estudio(reflect(-v,n),0.22+0.2*poro)*f*uBarniz*2.0,1.0);
        }`,
    });
  }

  // Pétalo u hoja: deja pasar la luz por detrás. Usa las uv de la geometría: v va de la base (0) a la punta (1) y
  // u de borde a borde. `ramas`: nervios laterales de una hoja; con 0 dibuja las vetas finas de un pétalo.
  function hoja({ base = 0xfff0d8, medio = 0xf3a0c4, punta = 0xc92a78, nervio = 0xffffff, ramas = 0, brillo = 0.5 } = {}) {
    return new THREE.ShaderMaterial({
      uniforms: { uBase: { value: new THREE.Color(base) }, uMedio: { value: new THREE.Color(medio) }, uPunta: { value: new THREE.Color(punta) },
                  uNervio: { value: new THREE.Color(nervio) }, uRamas: { value: ramas }, uLustre: { value: brillo } },
      side: THREE.DoubleSide,
      vertexShader: `varying vec2 vUv; varying vec3 vN; varying vec3 vV;
        void main(){ vUv=uv; vN=normalMatrix*normal; vec4 mv=modelViewMatrix*vec4(position,1.0); vV=-mv.xyz; gl_Position=projectionMatrix*mv; }`,
      fragmentShader: `${RUIDO_GLSL}${ESTUDIO_GLSL}
        uniform vec3 uBase; uniform vec3 uMedio; uniform vec3 uPunta; uniform vec3 uNervio; uniform float uRamas; uniform float uLustre;
        varying vec2 vUv; varying vec3 vN; varying vec3 vV;
        void main(){
          vec3 n=normalize(vN), v=normalize(vV); if(dot(n,v)<0.0) n=-n;
          float x=vUv.x*2.0-1.0, y=vUv.y, linea;
          vec3 c=mix(mix(uBase,uMedio,smoothstep(0.0,0.5,y)),uPunta,smoothstep(0.45,1.0,y));
          if(uRamas>0.0){
            float d=abs(fract(y*uRamas)-0.5);
            linea=max(smoothstep(0.055,0.015,abs(x)),0.55*smoothstep(0.09,0.0,d)*(1.0-abs(x)));
            c*=0.8+0.3*smoothstep(0.0,0.5,d)+0.12*snoise(vec3(x*5.0,y*9.0,2.0));
            c=mix(c,uNervio,linea*0.6);
          } else {
            linea=snoise(vec3(x*13.0,y*1.6,3.0));
            c=mix(c,uPunta,0.2*smoothstep(0.1,0.8,linea)*smoothstep(0.1,0.5,y))*(0.94+0.06*linea);
          }
          c*=mix(0.5,1.0,smoothstep(0.0,0.35,y));
          float l=dot(n,normalize(vec3(-0.45,0.75,0.5)));
          vec3 luz=vec3(1.5,1.42,1.32)*max((l+0.3)/1.3,0.0)+vec3(0.3,0.33,0.4)*(0.6+0.4*n.y);
          vec3 pasa=c*c*vec3(1.5,1.25,1.0)*(max(-l,0.0)+0.35*pow(max(dot(-n,normalize(vec3(0.6,0.3,-0.7))),0.0),2.0));
          float f=0.03+0.6*pow(1.0-max(dot(n,v),0.0),4.0);
          gl_FragColor=vec4(c*luz+pasa+estudio(reflect(-v,n),0.35)*f*uLustre,1.0);
        }`,
    });
  }

  // Resplandor de fondo que siempre mira a la cámara: se deshace en jirones, sin borde de óvalo.
  function halo({ color = 0x4488ff, radio = 4, intensidad = 0.3 } = {}) {
    const material = new THREE.ShaderMaterial({
      uniforms: { uColor: { value: new THREE.Color(color) }, uR: { value: radio }, uInt: { value: intensidad }, uT: { value: 0 } },
      vertexShader: `varying vec2 vXY;
        void main(){ vXY=position.xy; float k=length(modelMatrix[1].xyz);
          gl_Position=projectionMatrix*(modelViewMatrix*vec4(0.0,0.0,0.0,1.0)+vec4(position.xy,0.0,0.0)*k); gl_Position.z=gl_Position.w*0.99999; }`,
      fragmentShader: `${RUIDO_GLSL}
        uniform vec3 uColor; uniform float uR; uniform float uInt; uniform float uT; varying vec2 vXY;
        void main(){ vec2 q=vXY/uR; float d=length(q)*(1.0+0.22*fbm(vec3(q*1.6,uT*0.04)));
          float l=pow(max(1.0-d,0.0),2.6)*(0.8+0.35*fbm(vec3(q*2.4+5.0,uT*0.05)));
          gl_FragColor=vec4(uColor*l*uInt,1.0); }`,
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    });
    const malla = new THREE.Mesh(new THREE.PlaneGeometry(radio * 2.4, radio * 2.4), material);
    malla.renderOrder = -1;
    return malla;
  }

  // Vidrio fino: casi invisible de frente, con reflejos de estudio y borde marcado. Va premultiplicado: el reflejo suma
  // luz y `opacidad` es solo lo que tapa. `brillo` es la luz propia que recoge de lo que haya dentro.
  function vidrio({ color = 0xdcecff, opacidad = 0.12, brillo = 0 } = {}) {
    return new THREE.ShaderMaterial({
      uniforms: { uColor: { value: new THREE.Color(color) }, uOp: { value: opacidad }, uBrillo: { value: brillo } },
      vertexShader: VERTEX_ESTUDIO,
      fragmentShader: `${ESTUDIO_GLSL}
        uniform vec3 uColor; uniform float uOp; uniform float uBrillo;
        varying vec3 vP; varying vec3 vNo; varying vec3 vN; varying vec3 vV;
        void main(){
          vec3 n=normalize(vN), v=normalize(vV); if(dot(n,v)<0.0) n=-n;
          float borde=1.0-max(dot(n,v),0.0), f=0.04+0.96*pow(borde,4.0);
          vec3 luz=estudio(reflect(-v,n),0.16)*(0.05+0.55*f)+uColor*(0.10*borde*borde+uBrillo*(0.25+borde));
          gl_FragColor=vec4(luz*mix(vec3(1.0),uColor,0.5),clamp(uOp+0.55*f,0.0,1.0));
        }`,
      transparent: true, depthWrite: false, side: THREE.DoubleSide,
      blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor,
    });
  }

  function tubo(puntos, radio = 0.05, material) {
    const v = puntos.map(aV3);
    const curva = new THREE.CatmullRomCurve3(v);
    const g = new THREE.TubeGeometry(curva, Math.max(8, v.length * 8), radio, 8, false);
    return new THREE.Mesh(g, material || new THREE.MeshStandardMaterial({ color: 0xcccccc }));
  }

  // Devuelve un manejador {centro: Vector3, radio, fuerza} que se puede modificar cada cuadro.
  function distorsion({ centro, radio = 1, fuerza = 0.5 }) {
    const lente = { centro: aV3(centro), radio, fuerza, grupo };
    lentes.push(lente);
    return lente;
  }

  return { ruidoGLSL: RUIDO_GLSL, estudioGLSL: ESTUDIO_GLSL, particulas, brilloBorde, metal, vidrio, solido, madera, hoja, halo, tubo, distorsion, reescalar };
}
