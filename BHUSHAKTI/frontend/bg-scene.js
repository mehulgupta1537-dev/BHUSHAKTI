/* BHUSHAKTI v3 — GPU-Accelerated 4-Stage Topographic Particle & Silk-Filament Studio Background */
'use strict';

(function initBhushaktiBg() {
  const noopApi = {
    setScroll() {},
    setRisk() {},
    setPaused() {},
    setExternalBusy() {},
  };

  const canvas = document.getElementById('sceneBg');
  if (!canvas || typeof THREE === 'undefined') {
    window.BhushaktiBg = noopApi;
    return;
  }

  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({
      canvas,
      alpha: true,
      antialias: true,
      powerPreference: 'high-performance',
    });
  } catch {
    window.BhushaktiBg = noopApi;
    return;
  }

  const updateRendererSize = () => {
    const w = Math.max(1, window.innerWidth);
    const h = Math.max(1, window.innerHeight);
    const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
    renderer.setPixelRatio(dpr);
    renderer.setSize(w, h, false);
    return { w, h, dpr };
  };

  const initialDims = updateRendererSize();
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(46, initialDims.w / initialDims.h, 0.1, 120);
  camera.position.set(0, 0.45, 11.6);

  // 64 silk strands × 96 nodes = 6,144 vertices (all morphing & wave math runs in GLSL)
  const STRANDS = 64;
  const PER_STRAND = 96;
  const COUNT = STRANDS * PER_STRAND;

  const pos0 = new Float32Array(COUNT * 3); // 0: Topographic Ridge Peak
  const pos1 = new Float32Array(COUNT * 3); // 1: Sweeping Fiber-Optic Contour Streams
  const pos2 = new Float32Array(COUNT * 3); // 2: Sculptural Braided Tectonic Torus
  const pos3 = new Float32Array(COUNT * 3); // 3: Orbital Meridian Sphere
  const attrs = new Float32Array(COUNT * 4); // x: strandNorm, y: alongNorm, z: seed, w: tipWeight

  const ridgeNoise = (x, z) =>
    Math.sin(x * 0.72) * Math.cos(z * 0.65) * 1.12 +
    Math.sin(x * 1.68 + z * 1.08) * 0.46 +
    Math.cos(x * 2.85 - z * 2.25) * 0.2;

  for (let i = 0; i < COUNT; i++) {
    const i3 = i * 3;
    const i4 = i * 4;
    const strand = i % STRANDS;
    const step = Math.floor(i / STRANDS);
    const sNorm = strand / (STRANDS - 1) - 0.5; // -0.5..0.5
    const u = (step / (PER_STRAND - 1)) * 2 - 1; // -1..1 along strand
    const along = step / (PER_STRAND - 1); // 0..1

    // 0: Topographic Ridge Peak — sculpted wide across right & center-right hero canvas
    const rx = u * 5.8;
    const rz = sNorm * 8.6;
    const dist = Math.hypot(rx * 0.38, rz * 0.42);
    const peak = Math.max(0, 1.56 - dist * 0.78);
    pos0[i3] = rx + 2.05;
    pos0[i3 + 1] = peak * 3.35 + ridgeNoise(rx * 0.85, rz * 0.85) * 0.72 - 0.85;
    pos0[i3 + 2] = rz;

    // 1: Sweeping Fiber-Optic Contour Streams
    const sweepAngle = sNorm * 2.15;
    const curve = Math.sin(u * 2.55 + sNorm * 5.0);
    pos1[i3] = u * 8.2 + Math.cos(sNorm * 5.8) * 0.6;
    pos1[i3 + 1] = curve * 1.52 + sNorm * 3.7 + u * 0.95;
    pos1[i3 + 2] = Math.cos(u * 2.1 + sweepAngle * 2.3) * 2.15 - Math.abs(u) * 0.75;

    // 2: Sculptural Braided Tectonic Torus
    const majorA = along * Math.PI * 2;
    const braidPhase = (strand / STRANDS) * Math.PI * 2 + majorA * 3.0;
    const R = 3.12 + 0.26 * Math.sin(majorA * 2.0 + sNorm * 3.0);
    const r = 0.9 + 0.22 * Math.cos(majorA * 5.0 + strand * 0.42);
    pos2[i3] = (R + r * Math.cos(braidPhase)) * Math.cos(majorA);
    pos2[i3 + 1] = (R + r * Math.cos(braidPhase)) * Math.sin(majorA);
    pos2[i3 + 2] = r * Math.sin(braidPhase) * 1.12;

    // 3: Orbital Meridian Sphere (latitude/longitude filaments + golden harmonic ripples)
    const merAngle = (strand / STRANDS) * Math.PI * 2;
    const latAngle = (along - 0.5) * Math.PI * 0.92;
    const rad = 3.95 + 0.14 * Math.sin(along * 12.0 + merAngle * 3.0);
    pos3[i3] = rad * Math.cos(latAngle) * Math.cos(merAngle);
    pos3[i3 + 1] = rad * Math.sin(latAngle);
    pos3[i3 + 2] = rad * Math.cos(latAngle) * Math.sin(merAngle);

    attrs[i4] = strand / STRANDS;
    attrs[i4 + 1] = along;
    attrs[i4 + 2] = ((strand * 37 + step * 13) % 97) / 97;
    const tipOffset = step - (PER_STRAND - 6);
    attrs[i4 + 3] = tipOffset >= 0 ? Math.min(1.0, (tipOffset + 1) / 6.0) : 0.0;
  }

  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.BufferAttribute(pos0, 3));
  geometry.setAttribute('aTarget1', new THREE.BufferAttribute(pos1, 3));
  geometry.setAttribute('aTarget2', new THREE.BufferAttribute(pos2, 3));
  geometry.setAttribute('aTarget3', new THREE.BufferAttribute(pos3, 3));
  geometry.setAttribute('aAttr', new THREE.BufferAttribute(attrs, 4));

  const sharedUniforms = {
    uMorph: { value: 0.0 },
    uTime: { value: 0.0 },
    uPointer: { value: new THREE.Vector2(0, 0) },
    uRisk: { value: 0.22 },
    uVelocity: { value: 0.0 },
    uPixelRatio: { value: initialDims.dpr },
  };

  const vertexShaderBody = `
    attribute vec3 aTarget1;
    attribute vec3 aTarget2;
    attribute vec3 aTarget3;
    attribute vec4 aAttr;

    uniform float uMorph;
    uniform float uTime;
    uniform vec2 uPointer;
    uniform float uRisk;
    uniform float uVelocity;
    uniform float uPixelRatio;

    varying vec4 vAttr;
    varying float vViewDepth;
    varying float vGlow;

    vec3 computeMorphedPosition() {
      float m01 = smoothstep(0.0, 1.0, uMorph);
      float m12 = smoothstep(1.0, 2.0, uMorph);
      float m23 = smoothstep(2.0, 3.0, uMorph);

      vec3 p = mix(position, aTarget1, m01);
      p = mix(p, aTarget2, m12);
      p = mix(p, aTarget3, m23);

      // Gentle multi-harmonic contour breathing
      float wavePhase = uTime * (0.78 + uRisk * 0.45) + aAttr.y * 6.2831 + aAttr.x * 9.4247;
      p.y += sin(wavePhase) * 0.085;
      p.z += cos(wavePhase * 0.72) * 0.065;

      // Subtle kinetic expansion during fast scroll
      p *= (1.0 + uVelocity * 0.035);

      // Cursor field swirl & gentle elevation deflection (100% GPU)
      vec2 pWorld = vec2(uPointer.x * 5.8, uPointer.y * 3.6);
      vec2 delta = p.xy - pWorld;
      float d2 = dot(delta, delta);
      float falloff = smoothstep(7.4, 0.0, d2);
      vec2 dir = delta * inversesqrt(max(d2, 0.005));
      vec2 swirl = vec2(-dir.y, dir.x) * 0.30 + dir;
      float deflect = falloff * (0.38 + uRisk * 0.26 + uVelocity * 0.18);
      p.xy += swirl * deflect;
      p.z += falloff * 0.85;

      return p;
    }
  `;

  const pointsMaterial = new THREE.ShaderMaterial({
    uniforms: sharedUniforms,
    transparent: true,
    depthWrite: false,
    blending: THREE.NormalBlending,
    vertexShader: `
      ${vertexShaderBody}
      void main() {
        vAttr = aAttr;
        vec3 morphed = computeMorphedPosition();
        vec4 mvPosition = modelViewMatrix * vec4(morphed, 1.0);
        vViewDepth = clamp((-mvPosition.z - 4.0) / 14.0, 0.0, 1.0);
        vGlow = aAttr.w;

        float baseSize = mix(2.5, 8.2, pow(aAttr.w, 0.8));
        float pulse = 1.0 + 0.18 * sin(uTime * 2.2 + aAttr.x * 12.0) * aAttr.w;
        gl_PointSize = baseSize * pulse * uPixelRatio * (12.8 / max(2.2, -mvPosition.z));
        gl_Position = projectionMatrix * mvPosition;
      }
    `,
    fragmentShader: `
      uniform float uRisk;
      varying vec4 vAttr;
      varying float vViewDepth;
      varying float vGlow;

      void main() {
        vec2 cxy = 2.0 * gl_PointCoord - 1.0;
        float r = length(cxy);
        if (r > 1.0) discard;

        // Crisp charcoal-slate & mineral-teal body with radiant copper-amber leading tip clusters
        vec3 slateDeep = vec3(0.118, 0.161, 0.231);   // #1e293b
        vec3 slateMid  = vec3(0.200, 0.255, 0.333);   // #334155
        vec3 tealMin   = vec3(0.059, 0.463, 0.431);   // #0f766e
        vec3 copper    = vec3(0.976, 0.451, 0.086);   // #f97316
        vec3 amber     = vec3(0.984, 0.749, 0.141);   // #fbbf24

        float strandMix = fract(vAttr.x * 3.0 + vAttr.z * 0.45);
        vec3 strandCol = mix(slateDeep, slateMid, strandMix);
        strandCol = mix(strandCol, tealMin, smoothstep(0.28, 0.86, vAttr.y) * 0.78);

        vec3 tipCol = mix(copper, amber, 0.42 + 0.38 * vGlow - uRisk * 0.22);
        vec3 col = mix(strandCol, tipCol, smoothstep(0.84, 0.97, vAttr.y));

        float disc = 1.0 - smoothstep(0.18, 0.56, r);
        float tipHalo = (1.0 - smoothstep(0.12, 0.96, r)) * vGlow;
        float depthFade = mix(1.0, 0.62, vViewDepth);
        float baseAlpha = mix(0.68, 0.96, vGlow) * depthFade;
        float alpha = clamp(disc * baseAlpha + tipHalo * 0.58, 0.0, 0.96);

        gl_FragColor = vec4(col, alpha);
      }
    `,
  });

  // Silk-filament lines sharing the exact same vertex buffers
  const filamentIndices = [];
  for (let s = 0; s < STRANDS; s++) {
    for (let k = s; k + STRANDS < COUNT; k += STRANDS) {
      filamentIndices.push(k, k + STRANDS);
    }
  }
  const lineGeometry = new THREE.BufferGeometry();
  lineGeometry.setAttribute('position', geometry.attributes.position);
  lineGeometry.setAttribute('aTarget1', geometry.attributes.aTarget1);
  lineGeometry.setAttribute('aTarget2', geometry.attributes.aTarget2);
  lineGeometry.setAttribute('aTarget3', geometry.attributes.aTarget3);
  lineGeometry.setAttribute('aAttr', geometry.attributes.aAttr);
  lineGeometry.setIndex(filamentIndices);

  const lineMaterial = new THREE.ShaderMaterial({
    uniforms: sharedUniforms,
    transparent: true,
    depthWrite: false,
    blending: THREE.NormalBlending,
    vertexShader: `
      ${vertexShaderBody}
      void main() {
        vAttr = aAttr;
        vec3 morphed = computeMorphedPosition();
        vec4 mvPosition = modelViewMatrix * vec4(morphed, 1.0);
        vViewDepth = clamp((-mvPosition.z - 4.0) / 14.0, 0.0, 1.0);
        vGlow = aAttr.w;
        gl_Position = projectionMatrix * mvPosition;
      }
    `,
    fragmentShader: `
      uniform float uMorph;
      uniform float uVelocity;
      varying vec4 vAttr;
      varying float vViewDepth;
      varying float vGlow;

      void main() {
        vec3 slate = vec3(0.118, 0.161, 0.231);
        vec3 teal  = vec3(0.059, 0.463, 0.431);
        vec3 copper = vec3(0.976, 0.451, 0.086);

        vec3 col = mix(slate, teal, smoothstep(0.22, 0.82, vAttr.y));
        col = mix(col, copper, smoothstep(0.88, 0.99, vAttr.y));

        float streamBoost = sin(min(1.0, uMorph / 2.2) * 3.14159) * 0.14;
        float alongAlpha = mix(0.22, 0.52, smoothstep(0.0, 0.92, vAttr.y));
        float depthFade = mix(1.0, 0.66, vViewDepth);
        float alpha = (alongAlpha + streamBoost + uVelocity * 0.06) * depthFade;

        gl_FragColor = vec4(col, clamp(alpha, 0.16, 0.58));
      }
    `,
  });

  const group = new THREE.Group();
  const points = new THREE.Points(geometry, pointsMaterial);
  const filaments = new THREE.LineSegments(lineGeometry, lineMaterial);
  group.add(filaments);
  group.add(points);
  scene.add(group);

  let targetScroll = 0;
  let smoothScroll = 0;
  let lastSmoothScroll = 0;
  let targetRisk = 0.22;
  let smoothRisk = 0.22;
  let pointerTargetX = 0;
  let pointerTargetY = 0;
  let smoothPointerX = 0;
  let smoothPointerY = 0;

  let motionPaused = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  let externalBusy = false;
  let rafId = null;
  let lastTs = performance.now();
  let elapsed = 0;

  const renderFrame = (dt) => {
    elapsed += dt;

    smoothScroll += (targetScroll - smoothScroll) * 0.09;
    const scrollDelta = Math.abs(smoothScroll - lastSmoothScroll);
    lastSmoothScroll = smoothScroll;

    const targetVel = Math.min(1.8, scrollDelta * 95.0);
    sharedUniforms.uVelocity.value += (targetVel - sharedUniforms.uVelocity.value) * 0.12;

    smoothRisk += (targetRisk - smoothRisk) * 0.06;
    smoothPointerX += (pointerTargetX - smoothPointerX) * 0.07;
    smoothPointerY += (pointerTargetY - smoothPointerY) * 0.07;

    sharedUniforms.uMorph.value = smoothScroll * 3.0;
    sharedUniforms.uTime.value = elapsed;
    sharedUniforms.uRisk.value = smoothRisk;
    sharedUniforms.uPointer.value.set(smoothPointerX, smoothPointerY);

    camera.position.x += (smoothPointerX * 0.42 - camera.position.x) * 0.05;
    camera.position.y += (0.45 + smoothPointerY * 0.28 - camera.position.y) * 0.05;
    camera.lookAt(0, 0, 0);

    group.rotation.y += dt * (0.048 + smoothRisk * 0.08 + sharedUniforms.uVelocity.value * 0.05);
    group.rotation.x = smoothPointerY * 0.14 + smoothScroll * 0.26;
    group.rotation.z = -smoothPointerX * 0.08;

    renderer.render(scene, camera);
  };

  const isLoopAllowed = () => !document.hidden && !motionPaused && !externalBusy;

  const tick = (now) => {
    if (!isLoopAllowed()) {
      rafId = null;
      return;
    }
    const dt = Math.min(0.05, Math.max(0.001, (now - lastTs) / 1000));
    lastTs = now;
    renderFrame(dt);
    rafId = requestAnimationFrame(tick);
  };

  const syncLoop = () => {
    if (isLoopAllowed()) {
      if (!rafId) {
        lastTs = performance.now();
        rafId = requestAnimationFrame(tick);
      }
    } else if (rafId) {
      cancelAnimationFrame(rafId);
      rafId = null;
    }
  };

  window.addEventListener(
    'pointermove',
    (e) => {
      if (motionPaused || externalBusy) return;
      pointerTargetX = (e.clientX / Math.max(1, window.innerWidth)) * 2 - 1;
      pointerTargetY = -((e.clientY / Math.max(1, window.innerHeight)) * 2 - 1);
    },
    { passive: true }
  );

  window.addEventListener(
    'resize',
    () => {
      const dims = updateRendererSize();
      camera.aspect = dims.w / dims.h;
      camera.updateProjectionMatrix();
      sharedUniforms.uPixelRatio.value = dims.dpr;
      if (!isLoopAllowed() && !externalBusy) {
        renderer.render(scene, camera);
      }
    },
    { passive: true }
  );

  document.addEventListener('visibilitychange', syncLoop);

  // Initial static frame so first paint is crisp even if reduced-motion is enabled
  renderFrame(0.016);
  syncLoop();

  window.BhushaktiBg = {
    setScroll(p) {
      targetScroll = Math.max(0, Math.min(1, Number(p) || 0));
      if (motionPaused && !externalBusy && !document.hidden) {
        smoothScroll = targetScroll;
        sharedUniforms.uMorph.value = smoothScroll * 3.0;
        renderer.render(scene, camera);
      }
    },
    setRisk(r) {
      targetRisk = Math.max(0, Math.min(1, Number(r) || 0));
    },
    setPaused(b) {
      motionPaused = Boolean(b);
      syncLoop();
    },
    setExternalBusy(b) {
      externalBusy = Boolean(b);
      syncLoop();
    },
  };
})();
