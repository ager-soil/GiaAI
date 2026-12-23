/* Gia's lightweight procedural Three.js hologram. All assets are local. */
(function () {
  "use strict";
  const THREE = window.THREE;
  const root = document.getElementById("avatar-root");
  const fallback = document.getElementById("avatar-fallback");
  if (!THREE || !root) {
    if (fallback) fallback.hidden = false;
    return;
  }

  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({
      alpha: true, antialias: false, powerPreference: "low-power",
      stencil: false, depth: true
    });
  } catch (error) {
    if (fallback) fallback.hidden = false;
    console.error("Gia avatar WebGL unavailable:", error);
    return;
  }

  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.15));
  renderer.setSize(root.clientWidth || 600, root.clientHeight || 600, false);
  renderer.setClearColor(0x00030a, 0);
  renderer.outputEncoding = THREE.sRGBEncoding;
  renderer.toneMapping = THREE.NoToneMapping;
  root.appendChild(renderer.domElement);

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(34, 1, 0.1, 40);
  camera.position.set(0, 0.05, 9.6);

  const cyan = 0x36dfff, ice = 0xb9f7ff, teal = 0x20f0c0;
  const blue = 0x1689e8, green = 0x45ff9a;
  const holo = (color, opacity, extra) => new THREE.MeshBasicMaterial(Object.assign({
    color, transparent: true, opacity, blending: THREE.AdditiveBlending,
    depthWrite: false, side: THREE.DoubleSide
  }, extra || {}));
  const lineMat = (color, opacity) => new THREE.LineBasicMaterial({
    color, transparent: true, opacity, blending: THREE.AdditiveBlending,
    depthWrite: false
  });

  const character = new THREE.Group();
  scene.add(character);
  const bodyGroup = new THREE.Group();
  character.add(bodyGroup);
  const headGroup = new THREE.Group();
  headGroup.position.set(0, 1.12, 0.12);
  character.add(headGroup);
  const hairGroup = new THREE.Group();
  hairGroup.position.set(0, 1.12, 0.02);
  character.add(hairGroup);

  // Dark translucent bust volume with bright holographic edge work.
  const torsoPoints = [
    new THREE.Vector2(0.02, -3.15), new THREE.Vector2(0.48, -2.92),
    new THREE.Vector2(0.78, -2.48), new THREE.Vector2(1.05, -1.78),
    new THREE.Vector2(1.14, -1.18), new THREE.Vector2(0.92, -0.78),
    new THREE.Vector2(0.56, -0.58), new THREE.Vector2(0.34, -0.28),
    new THREE.Vector2(0.27, 0.05), new THREE.Vector2(0.02, 0.12)
  ];
  const torsoGeo = new THREE.LatheGeometry(torsoPoints, 36);
  const torso = new THREE.Mesh(torsoGeo, new THREE.MeshBasicMaterial({
    color: 0x052338, transparent: true, opacity: 0.76,
    side: THREE.DoubleSide, blending: THREE.AdditiveBlending
  }));
  torso.position.y = -0.2;
  bodyGroup.add(torso);

  const shoulderGeo = new THREE.SphereGeometry(1, 24, 14);
  const shoulders = new THREE.Mesh(shoulderGeo, holo(0x063c54, 0.44));
  shoulders.scale.set(1.28, 0.42, 0.42);
  shoulders.position.set(0, -0.83, 0.02);
  bodyGroup.add(shoulders);

  const neck = new THREE.Mesh(
    new THREE.CylinderGeometry(0.22, 0.28, 0.75, 24, 1, true),
    holo(0x0a6680, 0.38)
  );
  neck.position.set(0, -0.12, 0.08);
  bodyGroup.add(neck);

  // Bust contour and layered clothing lines.
  function line(points, material, parent, tubular, radius) {
    const curve = new THREE.CatmullRomCurve3(points.map(p => new THREE.Vector3(p[0], p[1], p[2] || 0)));
    const geometry = tubular
      ? new THREE.TubeGeometry(curve, Math.max(24, points.length * 5), radius || 0.008, 4, false)
      : new THREE.BufferGeometry().setFromPoints(curve.getPoints(48));
    const object = tubular ? new THREE.Mesh(geometry, material) : new THREE.Line(geometry, material);
    parent.add(object);
    return object;
  }
  line([[-1.16,-1.03,0.1],[-1.1,-1.62,0.14],[-0.88,-2.18,0.16],[-0.48,-2.65,0.18],[0,-3.0,0.2],[0.5,-2.67,0.18],[0.92,-2.2,0.15],[1.14,-1.62,0.12],[1.12,-1.04,0.1]], holo(cyan,0.42), bodyGroup,true,0.009);
  line([[-1.0,-1.24,0.18],[-0.55,-1.12,0.2],[0,-1.25,0.22],[0.58,-1.48,0.2],[1.0,-1.55,0.16]], holo(green,0.5), bodyGroup,true,0.008);
  line([[-0.86,-1.55,0.18],[-0.3,-1.72,0.2],[0.3,-1.88,0.2],[0.86,-1.72,0.18]], holo(cyan,0.28), bodyGroup,true,0.007);
  line([[-0.82,-2.05,0.18],[-0.35,-2.18,0.2],[0.18,-2.22,0.2],[0.72,-2.02,0.18]], holo(teal,0.32), bodyGroup,true,0.007);

  // Face: the original silhouette is rebuilt as an extruded, genuinely 3D mesh.
  const faceOutline = [
    [715,214],[660,222],[618,300],[570,372],[533,425],[541,482],
    [588,526],[632,549],[672,559],[706,543],[737,500],[758,446],
    [771,385],[776,310],[762,248]
  ];
  const faceShape = new THREE.Shape();
  faceOutline.forEach((p, i) => {
    const x = (p[0] - 654) / 220;
    const y = (386 - p[1]) / 220;
    if (i === 0) faceShape.moveTo(x, y); else faceShape.lineTo(x, y);
  });
  faceShape.closePath();
  // Build the face as one batched point cloud. The faint core preserves facial
  // volume while thousands of surface points create the holographic particle skin.
  const faceCore = new THREE.Mesh(new THREE.ShapeGeometry(faceShape, 8), new THREE.MeshBasicMaterial({
    color: 0x05263b, transparent: true, opacity: 0.16,
    blending: THREE.AdditiveBlending, side: THREE.DoubleSide, depthWrite: false
  }));
  faceCore.position.z = 0.34;
  headGroup.add(faceCore);

  function pointInFace(x, y, polygon) {
    let inside = false;
    for (let i = 0, j = polygon.length - 1; i < polygon.length; j = i++) {
      const xi = polygon[i][0], yi = polygon[i][1];
      const xj = polygon[j][0], yj = polygon[j][1];
      const crosses = ((yi > y) !== (yj > y)) &&
        (x < (xj - xi) * (y - yi) / ((yj - yi) || 0.000001) + xi);
      if (crosses) inside = !inside;
    }
    return inside;
  }
  const normalizedFace = faceOutline.map(p => [(p[0] - 654) / 220, (386 - p[1]) / 220]);
  const faceParticleCount = 4400;
  const faceParticlePositions = new Float32Array(faceParticleCount * 3);
  const faceParticleColors = new Float32Array(faceParticleCount * 3);
  const faceColor = new THREE.Color();
  let faceSeed = 0x51a7c3;
  function faceRandom() {
    faceSeed = (faceSeed * 1664525 + 1013904223) >>> 0;
    return faceSeed / 4294967296;
  }
  let placed = 0, attempts = 0;
  while (placed < faceParticleCount && attempts < faceParticleCount * 30) {
    attempts++;
    const x = -0.57 + faceRandom() * 1.14;
    const y = -0.82 + faceRandom() * 1.78;
    if (!pointInFace(x, y, normalizedFace)) continue;
    const index = placed * 3;
    faceParticlePositions[index] = x + (faceRandom() - 0.5) * 0.012;
    faceParticlePositions[index + 1] = y + (faceRandom() - 0.5) * 0.012;
    faceParticlePositions[index + 2] = 0.405 + faceRandom() * 0.105;
    const hue = y > 0.35 ? 0.53 : (faceRandom() > 0.78 ? 0.43 : 0.52);
    const lightness = 0.57 + faceRandom() * 0.22;
    faceColor.setHSL(hue, 0.88, lightness);
    faceParticleColors[index] = faceColor.r;
    faceParticleColors[index + 1] = faceColor.g;
    faceParticleColors[index + 2] = faceColor.b;
    placed++;
  }
  const faceParticlesGeo = new THREE.BufferGeometry();
  faceParticlesGeo.setAttribute("position", new THREE.BufferAttribute(faceParticlePositions.subarray(0, placed * 3), 3));
  faceParticlesGeo.setAttribute("color", new THREE.BufferAttribute(faceParticleColors.subarray(0, placed * 3), 3));
  const faceParticleMaterial = new THREE.PointsMaterial({
    size: 0.016, vertexColors: true, transparent: true, opacity: 0.78,
    blending: THREE.AdditiveBlending, depthWrite: false, sizeAttenuation: true
  });
  const faceParticles = new THREE.Points(faceParticlesGeo, faceParticleMaterial);
  headGroup.add(faceParticles);

  // A fine bridge and tip light make the face read more clearly at a glance.
  line([[0.015,0.08,0.515],[0.025,-0.06,0.525],[0.045,-0.19,0.525],[0.02,-0.24,0.52]],
    holo(0x63eaff,0.22), headGroup, true, 0.006);

  const faceRimPoints = faceOutline.map(p => [
    (p[0] - 654) / 220, (386 - p[1]) / 220, 0.49
  ]);
  faceRimPoints.push(faceRimPoints[0]);
  line(faceRimPoints, holo(cyan, 0.72), headGroup, true, 0.008);

  // Subtle facial cues: luminous eyes and a responsive mouth, not a realistic skin texture.
  const eyeMat = holo(0x8befff, 0.52);
  const eyeGeo = new THREE.SphereGeometry(0.075, 12, 8);
  const eyeL = new THREE.Mesh(eyeGeo, eyeMat);
  const eyeR = new THREE.Mesh(eyeGeo, eyeMat);
  eyeL.scale.set(1.4, 0.38, 0.22); eyeR.scale.set(1.4, 0.38, 0.22);
  eyeL.position.set(-0.36, 0.13, 0.51); eyeR.position.set(0.36, 0.13, 0.51);
  headGroup.add(eyeL, eyeR);
  const mouth = new THREE.Mesh(
    new THREE.SphereGeometry(0.13, 16, 10),
    holo(0x9df6ff, 0.72)
  );
  mouth.scale.set(1.0, 0.12, 0.2);
  mouth.position.set(0.02, -0.36, 0.52);
  headGroup.add(mouth);
  const jaw = new THREE.Mesh(
    new THREE.TorusGeometry(0.22, 0.006, 4, 24, Math.PI),
    holo(0x38d9ee, 0.28)
  );
  jaw.rotation.z = Math.PI;
  jaw.position.set(0.02, -0.44, 0.48);
  headGroup.add(jaw);

  // Fine face scan grid, kept light enough for integrated graphics.
  const gridPositions = [];
  for (let row = 0; row < 8; row++) {
    const y = -0.72 + row * 0.19;
    const width = 0.42 + 0.18 * Math.sin((row / 7) * Math.PI);
    gridPositions.push(-width,y,0.455, width,y,0.455);
  }
  for (let col = -3; col <= 3; col++) {
    const x = col * 0.13;
    gridPositions.push(x,-0.75,0.456, x,0.72,0.456);
  }
  const faceGridGeo = new THREE.BufferGeometry();
  faceGridGeo.setAttribute("position", new THREE.Float32BufferAttribute(gridPositions,3));
  headGroup.add(new THREE.LineSegments(faceGridGeo, lineMat(0x5bdcf2,0.14)));

  // Hair cap volume and bun.
  const cap = new THREE.Mesh(
    new THREE.SphereGeometry(0.92, 24, 16),
    new THREE.MeshBasicMaterial({color:0x062b48,transparent:true,opacity:0.48,side:THREE.DoubleSide,blending:THREE.AdditiveBlending})
  );
  cap.scale.set(1.08,1.12,0.66);
  cap.position.set(-0.04,0.67,-0.18);
  hairGroup.add(cap);
  const bun = new THREE.Mesh(
    new THREE.SphereGeometry(0.42,18,12),
    holo(0x0b5b8c,0.45)
  );
  bun.scale.set(1.0,0.72,0.7);
  bun.position.set(-0.57,1.28,-0.2);
  hairGroup.add(bun);

  // A handful of luminous volume locks give the hair depth without heavy mesh counts.
  const lockMatA = holo(0x168fe0,0.38);
  const lockMatB = holo(0x28e9b7,0.32);
  const locks = [
    [[-0.55,0.86,-0.15],[-0.95,0.38,-0.05],[-1.22,-0.2,0.02],[-1.32,-0.92,0.08],[-0.95,-1.38,0.08]],
    [[-0.72,0.78,-0.12],[-1.1,0.28,-0.02],[-1.45,-0.2,0.03],[-1.42,-0.82,0.08],[-1.02,-1.12,0.1]],
    [[-0.5,0.96,-0.2],[-0.75,0.35,-0.18],[-0.88,-0.32,-0.08],[-0.74,-1.12,0.05],[-0.35,-1.55,0.1]],
    [[-0.42,1.0,-0.16],[-0.28,0.45,-0.08],[-0.38,-0.15,-0.02],[-0.22,-0.86,0.08],[0.12,-1.35,0.1]],
    [[-0.38,1.08,-0.22],[-0.05,0.58,-0.12],[0.25,0.12,-0.08],[0.5,-0.52,0.02],[0.72,-1.12,0.1]],
    [[0.12,1.15,-0.22],[0.5,0.7,-0.14],[0.88,0.2,-0.08],[1.02,-0.42,0.04],[0.8,-0.98,0.1]],
    [[0.45,0.98,-0.18],[0.86,0.5,-0.12],[1.18,0.05,-0.02],[1.25,-0.48,0.08],[0.95,-0.84,0.1]],
    [[0.58,0.85,-0.2],[0.88,0.42,-0.15],[1.12,0.05,-0.06],[1.38,-0.4,0.04],[1.12,-0.76,0.1]],
    [[-0.8,0.7,-0.18],[-1.15,0.85,-0.12],[-1.55,0.72,-0.02],[-1.72,0.35,0.08],[-1.4,0.05,0.1]],
    [[-0.7,1.12,-0.22],[-0.9,1.55,-0.16],[-0.45,1.82,-0.1],[0.08,1.78,-0.04],[0.48,1.35,0.04]],
    [[-0.3,1.38,-0.24],[0.02,1.8,-0.2],[0.48,1.86,-0.12],[0.82,1.48,-0.06],[0.92,1.0,0.04]],
    [[0.18,1.28,-0.24],[0.58,1.65,-0.18],[0.95,1.58,-0.1],[1.12,1.08,-0.02],[1.04,0.68,0.08]]
  ];
  locks.forEach((points, i) => line(points, i % 3 === 0 ? lockMatB : lockMatA, hairGroup, true, 0.012 + (i % 3) * 0.002));

  // One batched dynamic line mesh for 150 fine hair filaments.
  const strandCount = 120, samples = 16, segmentsPerStrand = samples - 1;
  const strandPositions = new Float32Array(strandCount * segmentsPerStrand * 2 * 3);
  const strandColors = new Float32Array(strandPositions.length);
  const strandDefs = [];
  let cursor = 0;
  for (let i = 0; i < strandCount; i++) {
    const side = i < 60 ? -1 : 1;
    const t = (i % 60) / 59;
    const x0 = side * (0.28 + t * 0.55);
    const y0 = 1.18 - t * 0.42;
    const x1 = side * (0.72 + t * 0.72);
    const y1 = -0.68 - (t * 0.72);
    const bend = side * (0.18 + Math.sin(i * 1.71) * 0.18);
    const z = -0.1 + (i % 7) * 0.035;
    const phase = i * 1.618;
    const sway = 0.025 + (i % 5) * 0.009;
    strandDefs.push({x0,y0,x1,y1,bend,z,phase,sway});
    const c = new THREE.Color(i % 5 === 0 ? green : (i % 3 === 0 ? teal : blue));
    for (let j = 0; j < segmentsPerStrand * 2; j++) {
      strandColors[cursor++] = c.r;
      strandColors[cursor++] = c.g;
      strandColors[cursor++] = c.b;
    }
  }
  const strandsGeo = new THREE.BufferGeometry();
  strandsGeo.setAttribute("position", new THREE.BufferAttribute(strandPositions,3).setUsage(THREE.DynamicDrawUsage));
  strandsGeo.setAttribute("color", new THREE.BufferAttribute(strandColors,3));
  const strands = new THREE.LineSegments(strandsGeo, new THREE.LineBasicMaterial({
    vertexColors:true, transparent:true, opacity:0.42,
    blending:THREE.AdditiveBlending, depthWrite:false
  }));
  hairGroup.add(strands);

  // Floating holographic orbit rings.
  const orbitGroup = new THREE.Group();
  character.add(orbitGroup);
  const ringA = new THREE.Mesh(new THREE.TorusGeometry(1.72,0.006,4,100), holo(0x29d7ee,0.3));
  ringA.rotation.x = 1.18; ringA.rotation.y = 0.12; ringA.position.y = -0.55;
  orbitGroup.add(ringA);
  const ringB = new THREE.Mesh(new THREE.TorusGeometry(1.92,0.004,4,100), holo(0x35f3a5,0.22));
  ringB.rotation.x = 1.42; ringB.rotation.y = -0.2; ringB.position.y = -0.6;
  orbitGroup.add(ringB);
  const halo = new THREE.Mesh(new THREE.TorusGeometry(0.98,0.008,4,80), holo(0x168ce0,0.25));
  halo.position.set(0,2.25,-0.15);
  halo.rotation.x = 1.15;
  character.add(halo);

  // Small, low-cost particle field.
  const particleCount = 72;
  const particleData = new Float32Array(particleCount * 3);
  for (let i = 0; i < particleCount; i++) {
    const a = i * 2.399, radius = 1.35 + (i % 13) * 0.12;
    particleData[i*3] = Math.cos(a) * radius;
    particleData[i*3+1] = -1.4 + ((i * 17) % 31) / 12;
    particleData[i*3+2] = -0.2 + (i % 5) * 0.1;
  }
  const particleGeo = new THREE.BufferGeometry();
  particleGeo.setAttribute("position", new THREE.Float32BufferAttribute(particleData,3));
  const particles = new THREE.Points(particleGeo, new THREE.PointsMaterial({
    color:0x7ceeff, size:0.018, transparent:true, opacity:0.48,
    blending:THREE.AdditiveBlending, depthWrite:false, sizeAttenuation:true
  }));
  character.add(particles);

  const state = {
    mode:"idle", emotion:"neutral", music:false, musicLevel:0,
    beat:false, speechLevel:0, pointerX:0, pointerY:0
  };
  window.setGiaState = function (value) {
    if (["idle","listening","thinking","speaking"].includes(value)) state.mode = value;
  };
  window.setGiaEmotion = function (value) {
    if (["neutral","happy","curious","confused","empathetic","excited"].includes(value)) state.emotion = value;
  };
  window.setGiaMusic = function (active, level, beat) {
    state.music = !!active;
    state.musicLevel = Math.max(0, Math.min(1, Number(level) || 0));
    state.beat = !!beat;
  };
  window.setGiaSpeechLevel = function (level) {
    state.speechLevel = Math.max(0, Math.min(1, Number(level) || 0));
  };

  root.addEventListener("pointermove", function (event) {
    const rect = root.getBoundingClientRect();
    state.pointerX = ((event.clientX - rect.left) / Math.max(1,rect.width) - 0.5) * 2;
    state.pointerY = ((event.clientY - rect.top) / Math.max(1,rect.height) - 0.5) * 2;
  }, {passive:true});

  let width = 1, height = 1;
  function resize() {
    width = Math.max(1, root.clientWidth);
    height = Math.max(1, root.clientHeight);
    camera.aspect = width / height;
    camera.position.z = width / height < 0.82 ? 10.7 : 9.6;
    camera.updateProjectionMatrix();
    renderer.setSize(width,height,false);
  }
  const observer = typeof ResizeObserver !== "undefined" ? new ResizeObserver(resize) : null;
  if (observer) observer.observe(root); else window.addEventListener("resize",resize);
  resize();

  const clock = new THREE.Clock();
  let lastFrame = 0, hidden = document.hidden;
  document.addEventListener("visibilitychange", function () { hidden = document.hidden; });
  renderer.domElement.addEventListener("webglcontextlost", function (event) {
    event.preventDefault();
    if (fallback) { fallback.hidden = false; fallback.textContent = "3D rendering paused — WebGL context was lost."; }
  }, false);

  function updateStrands(time, sway) {
    const attr = strandsGeo.attributes.position;
    let offset = 0;
    for (let i = 0; i < strandDefs.length; i++) {
      const d = strandDefs[i];
      let prevX = 0, prevY = 0, prevZ = 0;
      for (let j = 0; j < samples; j++) {
        const t = j / (samples - 1), inv = 1 - t;
        const x = inv*inv*inv*d.x0 + 3*inv*inv*t*(d.x0+d.bend) + 3*inv*t*t*(d.x1-d.bend) + t*t*t*d.x1;
        const y = inv*inv*inv*d.y0 + 3*inv*inv*t*(d.y0+0.18) + 3*inv*t*t*(d.y1+0.35) + t*t*t*d.y1;
        const wave = Math.sin(time*1.35+d.phase-t*3.8) * d.sway * sway * t*t;
        const px = x + wave + state.pointerX*0.035*t;
        const py = y + Math.cos(time*0.9+d.phase-t*3.1)*d.sway*0.35*sway*t*t + state.pointerY*0.02*t;
        const pz = d.z + Math.sin(time*0.8+d.phase)*0.018*t;
        if (j > 0) {
          attr.array[offset++] = prevX; attr.array[offset++] = prevY; attr.array[offset++] = prevZ;
          attr.array[offset++] = px; attr.array[offset++] = py; attr.array[offset++] = pz;
        }
        prevX=px; prevY=py; prevZ=pz;
      }
    }
    attr.needsUpdate = true;
  }

  function animate(now) {
    requestAnimationFrame(animate);
    if (hidden || now - lastFrame < 32) return; // cap to ~30 FPS
    const delta = Math.min(clock.getDelta(),0.05);
    const time = clock.elapsedTime;
    lastFrame = now;

    const listening = state.mode === "listening" ? 1 : 0;
    const thinking = state.mode === "thinking" ? 1 : 0;
    const speaking = state.mode === "speaking" ? 1 : 0;
    const musicEnergy = state.music ? state.musicLevel : 0;
    const breath = Math.sin(time*1.15) * 0.018;
    const musicPulse = musicEnergy * (state.beat ? 0.12 : 0.035);

    bodyGroup.position.y += ((breath + musicPulse*0.16) - bodyGroup.position.y) * Math.min(1,delta*5);
    bodyGroup.scale.y += ((1 + breath*0.45 + musicPulse*0.08) - bodyGroup.scale.y) * Math.min(1,delta*4);
    bodyGroup.rotation.z += ((Math.sin(time*0.48)*0.012 + (listening*0.035)) - bodyGroup.rotation.z) * Math.min(1,delta*3);
    headGroup.rotation.y += ((state.pointerX*0.16 + (thinking*0.12) - (listening*0.05)) - headGroup.rotation.y) * Math.min(1,delta*3);
    headGroup.rotation.x += ((-state.pointerY*0.08 + Math.sin(time*0.45)*0.018 + thinking*0.06) - headGroup.rotation.x) * Math.min(1,delta*3);

    const emotionTilt = state.emotion === "curious" ? 0.09 : state.emotion === "empathetic" ? -0.045 : state.emotion === "excited" ? 0.035 : 0;
    headGroup.rotation.z += ((emotionTilt + (listening*0.018)) - headGroup.rotation.z) * Math.min(1,delta*2.5);
    const speech = Math.max(speaking*0.25, state.speechLevel);
    mouth.scale.y += ((0.12 + speech*1.35) - mouth.scale.y) * Math.min(1,delta*14);
    mouth.scale.x += ((1 + speech*0.12) - mouth.scale.x) * Math.min(1,delta*10);
    eyeL.scale.y = eyeR.scale.y = state.emotion === "happy" || state.emotion === "excited" ? 0.27 : 0.38;
    const moodGlow = state.emotion === "empathetic" ? 0.8 : state.emotion === "excited" ? 1.0 : 0.55;
    eyeMat.opacity = 0.35 + moodGlow*0.25 + listening*0.2;
    faceParticleMaterial.opacity = 0.70 + Math.sin(time*1.8)*0.055 + listening*0.06;
    faceParticles.scale.set(1 + musicEnergy*0.008, 1 + musicEnergy*0.012, 1);

    hairGroup.rotation.z += ((Math.sin(time*0.55)*0.018 + musicEnergy*0.035 + (state.beat?0.018:0)) - hairGroup.rotation.z) * Math.min(1,delta*3);
    updateStrands(time, 0.65 + musicEnergy*1.8 + listening*0.15);
    orbitGroup.rotation.y = Math.sin(time*0.16)*0.08;
    ringA.rotation.z += delta*(0.035 + musicEnergy*0.18);
    ringB.rotation.z -= delta*(0.025 + musicEnergy*0.12);
    halo.rotation.z = Math.sin(time*0.2)*0.08;
    particles.rotation.y = time*0.018;
    particles.position.y = Math.sin(time*0.5)*0.035;
    renderer.render(scene,camera);
  }
  requestAnimationFrame(animate);
})();