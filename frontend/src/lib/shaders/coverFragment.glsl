// Adapted from Thakuma07/Shopify-TheRenaissance-ScrollAnimation (MIT-style reference clone).
uniform sampler2D uTexture;
uniform vec2 uResolution;
uniform vec2 uImageResolution;
uniform float uDissolve;
uniform vec2 uCenter;
uniform float uTime;
uniform float uGrayscale;
uniform float uEdgeIntensity;
uniform float uEdgeBrightness;
uniform float uZoom;

varying vec2 vUv;

/* ---- Sobel Kernels ---- */
mat3 sobelX = mat3(
  -1.0, 0.0, 1.0,
  -2.0, 0.0, 2.0,
  -1.0, 0.0, 1.0
);

mat3 sobelY = mat3(
  -1.0, -2.0, -1.0,
   0.0,  0.0,  0.0,
   1.0,  2.0,  1.0
);

float getLuminance(vec3 color) {
  return dot(color, vec3(0.299, 0.587, 0.114));
}

float sobel(sampler2D tex, vec2 uv, vec2 texelSize) {
  float gx = 0.0;
  float gy = 0.0;

  for (int i = -1; i <= 1; i++) {
    for (int j = -1; j <= 1; j++) {
      vec2 offset = vec2(float(i), float(j)) * texelSize;
      float lum = getLuminance(texture2D(tex, uv + offset).rgb);
      gx += lum * sobelX[i + 1][j + 1];
      gy += lum * sobelY[i + 1][j + 1];
    }
  }

  return sqrt(gx * gx + gy * gy);
}

/* ---- Noise ---- */
float hash(vec2 p) {
  return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453);
}

float noise(vec2 p) {
  vec2 i = floor(p);
  vec2 f = fract(p);
  f = f * f * (3.0 - 2.0 * f);

  float a = hash(i);
  float b = hash(i + vec2(1.0, 0.0));
  float c = hash(i + vec2(0.0, 1.0));
  float d = hash(i + vec2(1.0, 1.0));

  return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

float fbm(vec2 p) {
  float value = 0.0;
  float amplitude = 0.5;
  float frequency = 1.0;

  for (int i = 0; i < 5; i++) {
    value += amplitude * noise(p * frequency);
    amplitude *= 0.5;
    frequency *= 2.0;
  }

  return value;
}

void main() {
  vec2 ratio = vec2(
    min((uResolution.x / uResolution.y) / (uImageResolution.x / uImageResolution.y), 1.0),
    min((uResolution.y / uResolution.x) / (uImageResolution.y / uImageResolution.x), 1.0)
  );

  vec2 uv = vec2(
    vUv.x * ratio.x + (1.0 - ratio.x) * 0.5,
    vUv.y * ratio.y + (1.0 - ratio.y) * 0.5
  );

  uv = uCenter + (uv - uCenter) / uZoom;
  vec4 texColor = texture2D(uTexture, uv);

  float gray = getLuminance(texColor.rgb);
  texColor.rgb = mix(texColor.rgb, vec3(gray), uGrayscale);

  vec2 centeredUv = vUv - uCenter;
  float aspect = uResolution.x / uResolution.y;
  centeredUv.x *= aspect;
  float dist = length(centeredUv);

  float noiseVal = fbm(vUv * 50.0) * 0.15;
  float normalizedDist = (dist + noiseVal) / length(vec2(aspect * 0.5, 0.5));

  float dissolveThreshold = uDissolve * 1.5;
  float dissolveMask = smoothstep(dissolveThreshold - 0.03, dissolveThreshold, normalizedDist);

  vec2 texelSize = 1.0 / uResolution;
  float edge = sobel(uTexture, uv, texelSize);
  edge = clamp(pow(edge, 0.7) * 2.0, 0.0, 1.0);
  float halo = sobel(uTexture, uv, texelSize * 3.0);
  halo = clamp(pow(halo, 0.6) * 1.6, 0.0, 1.0);

  vec3 finalColor = mix(texColor.rgb, vec3(0.0), uGrayscale);
  vec3 gold = vec3(1.0, 0.8, 0.36);
  finalColor += gold * edge * uEdgeIntensity * uEdgeBrightness * 1.6;
  finalColor += gold * halo * uEdgeIntensity * uEdgeBrightness * 0.55;

  gl_FragColor = vec4(finalColor, dissolveMask * texColor.a);
}
