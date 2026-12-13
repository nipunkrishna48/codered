// Adapted from Thakuma07/Shopify-TheRenaissance-ScrollAnimation (MIT-style reference clone).
uniform sampler2D uTexture;
uniform vec2 uResolution;
uniform vec2 uImageResolution;
uniform float uEdgeIntensity;
uniform float uDarkness;
uniform float uGrayscale;
uniform float uZoom;

varying vec2 vUv;

/* ---- Sobel Kernels ---- */
const mat3 sobelX = mat3(
  -1.0, 0.0, 1.0,
  -2.0, 0.0, 2.0,
  -1.0, 0.0, 1.0
);

const mat3 sobelY = mat3(
  -1.0, -2.0, -1.0,
   0.0,  0.0,  0.0,
   1.0,  2.0,  1.0
);

float cvLuminance(vec3 c) {
  return dot(c, vec3(0.299, 0.587, 0.114));
}

float sobelEdge(sampler2D tex, vec2 uv, vec2 texel) {
  float gx = 0.0;
  float gy = 0.0;

  for (int y = -1; y <= 1; y++) {
    for (int x = -1; x <= 1; x++) {
      vec2 offset = vec2(float(x), float(y)) * texel;
      float lum = cvLuminance(texture2D(tex, uv + offset).rgb);

      gx += lum * sobelX[x + 1][y + 1];
      gy += lum * sobelY[x + 1][y + 1];
    }
  }

  return length(vec2(gx, gy));
}

void main() {

  /* ---- Aspect-correct UVs ---- */
  vec2 ratio = vec2(
    min((uResolution.x / uResolution.y) / (uImageResolution.x / uImageResolution.y), 1.0),
    min((uResolution.y / uResolution.x) / (uImageResolution.y / uImageResolution.x), 1.0)
  );

  vec2 uv = vUv * ratio + (1.0 - ratio) * 0.5;

  uv = vec2(0.5) + (uv - vec2(0.5)) / uZoom;
  vec4 tex = texture2D(uTexture, uv);

  /* ---- Grayscale ---- */
  float gray = cvLuminance(tex.rgb);
  vec3 color = mix(tex.rgb, vec3(gray), uGrayscale);

  /* ---- Edge Detection ---- */
  vec2 texel = 1.0 / uResolution;
  float edge = sobelEdge(uTexture, uv, texel);

  // Sharper & cheaper contrast boost
  edge = smoothstep(0.15, 0.6, edge);
  float halo = sobelEdge(uTexture, uv, texel * 3.0);
  halo = smoothstep(0.1, 0.55, halo);
  edge = edge * 1.7 + halo * 0.6;
  edge *= uEdgeIntensity;

  /* ---- Darkness Mask ---- */
  vec3 base = mix(color, vec3(0.0), uDarkness);

  /* ---- Edge Glow Only ---- */
  vec3 finalColor = base + vec3(edge) * vec3(1.0, 0.8, 0.36);

  gl_FragColor = vec4(clamp(finalColor, 0.0, 1.0), tex.a);
}
