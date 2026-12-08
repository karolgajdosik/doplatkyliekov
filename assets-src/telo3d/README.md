# 3D telo – hologram

`scene.js` je zdroj pre `site/telo3d.js` (three.js 0.170.0, MIT, zbalené esbuildom).
Postava aj orgány sú poskladané priamo v kóde, nepoužíva sa žiadny cudzí 3D model.

Zostavenie (po zmene `scene.js`):

```
npm i --prefix /tmp/t3 three@0.170.0 esbuild@0.24.0
NODE_PATH=/tmp/t3/node_modules /tmp/t3/node_modules/.bin/esbuild assets-src/telo3d/scene.js \
  --bundle --minify --format=iife --target=es2018 --legal-comments=none \
  --banner:js="/* 3D telo – doplatkyliekov.sk. Obsahuje three.js (c) 2010-2024 three.js authors, MIT License */" \
  --outfile=site/telo3d.js
```

Ovládanie, režimy a panel sú v `site/telo.js`, stránku generuje `scripts/build_telo.py`.
