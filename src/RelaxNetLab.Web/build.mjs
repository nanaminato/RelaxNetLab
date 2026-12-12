import { copyFileSync } from 'node:fs';
import { build } from 'esbuild';
import { transformFileAsync } from '@babel/core';
import linker from '@angular/compiler-cli/linker/babel';

await build({
  entryPoints:['dist/js/main.js'], bundle:true, minify:true, legalComments:'linked',
  outfile:'dist/site/app.js', define:{ngDevMode:'false'},
  plugins:[{
    name:'angular-linker',
    setup(builder) {
      builder.onLoad({filter:/@angular[\\/].*\.mjs$/},async ({path}) => {
        const result=await transformFileAsync(path,{plugins:[linker],babelrc:false,configFile:false});
        return {contents:result.code,loader:'js'};
      });
    }
  }]
});
for (const asset of ['index.html','style.css']) copyFileSync('src/'+asset,'dist/site/'+asset);
