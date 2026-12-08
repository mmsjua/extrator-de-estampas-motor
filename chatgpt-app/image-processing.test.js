import test from "node:test";
import assert from "node:assert/strict";
import sharp from "sharp";
import {cropPreview, pixelArea, readSource} from "./image-processing.js";

const png=await sharp(Buffer.from([255,255,255,255,15,20,220,0,24,30,120,255,5,0,20,255]),{raw:{width:2,height:2,channels:4}}).png().toBuffer();
test("crop returns native pixels, keeping white and alpha",async()=>{
 const r=await cropPreview({operacao:"selecionar_area",imagem_base64:"data:image/png;base64,"+png.toString("base64"),area:{x:0,y:0,w:1,h:.5}});
 assert.equal(r.filename,"selecao.png");
 assert.equal(r.kind,"recorte_selecao");
 const {data,info}=await sharp(Buffer.from(r.png_base64,"base64")).raw().toBuffer({resolveWithObject:true});
 assert.deepEqual([info.width,info.height,info.channels],[2,1,4]);
 assert.deepEqual([...data],[255,255,255,255,15,20,220,0]);
});
test("selection required; bad coordinates do not silently return entire image",async()=>{
 await assert.rejects(cropPreview({operacao:"selecionar_area",imagem_base64:png.toString("base64")}),/Marque/);
 for (const box of [{x:0,y:0,w:0,h:1},{x:.9,y:.8,w:.2,h:.1},{x:-1,y:0,w:1,h:1}])
  assert.throws(()=>pixelArea(box,20,10),/Seleção inválida/);
});
test("crop matches the displayed EXIF-rotated portrait", async()=>{
 const jpg=await sharp({create:{width:80,height:40,channels:3,background:"#fec601"}}).jpeg().withMetadata({orientation:6}).toBuffer();
 const r=await cropPreview({operacao:"selecionar_area",imagem_base64:jpg.toString("base64"),area:{x:.5,y:.25,w:.5,h:.5}});
 const m=await sharp(Buffer.from(r.png_base64,"base64")).metadata();
 assert.deepEqual([m.width,m.height],[20,40]);
});
test("front, back and split operations never pass a crop as print-ready",async()=>{
 for(const op of ["frente","costas","fundo_logo","mangas","fundo","textos_artes","logo"]){
  const r=await cropPreview({operacao:op,imagem_base64:png.toString("base64")});
  assert.equal(r.kind,"previa");assert.equal(r.print_ready,false);assert.match(r.filename,/^previa_/);
 }
});
test("mismatched MIME and corrupt image are refused",async()=>{
 await assert.rejects(readSource("data:image/jpeg;base64,"+png.toString("base64")),/estática/);
 await assert.rejects(readSource("aaaa"),/ler a imagem/);
});
test("print export verifies true physical dimensions and 300 dpi",async()=>{
 const {exportFlatPrint}=await import("./image-processing.js");
 const art=await sharp({create:{width:580,height:730,channels:3,background:"#e43831"}}).png().toBuffer();
 const r=await exportFlatPrint({imagem_base64:art.toString("base64"),largura_cm:58,altura_cm:73});
 assert.deepEqual(r.dimensions,{width:6850,height:8622,dpi:300});
 const info=await sharp(Buffer.from(r.image_base64,"base64")).metadata();
 assert.deepEqual([info.width,info.height,info.density],[6850,8622,300]);
 await assert.rejects(exportFlatPrint({imagem_base64:art.toString("base64"),largura_cm:58,altura_cm:76}),/Proporção/);
 await assert.rejects(exportFlatPrint({imagem_base64:png.toString("base64"),largura_cm:10,altura_cm:10}),/transparência/);
});
