import sharp from "sharp";

export const limits = { file: 7_000_000, pixels: 20_000_000, output: 8_000_000 };
const formats = new Set(["png", "jpeg", "webp"]);
const useSharp = (input) => sharp(input, {limitInputPixels: limits.pixels, failOn: "warning"});

export async function readSource(value) {
  if (typeof value !== "string") throw new Error("Envie uma imagem PNG, JPEG ou WebP.");
  const match=value.match(/^data:image\/(png|jpeg|webp);base64,/i);
  const raw = match ? value.slice(match[0].length) : value;
  if (raw.length > Math.ceil(limits.file / 3) * 4) throw new Error("Imagem maior que 7 MB.");
  if (!/^[A-Za-z0-9+/]+={0,2}$/.test(raw) || raw.length % 4 === 1) throw new Error("Imagem inválida.");
  const bytes=Buffer.from(raw,"base64");
  if (!bytes.length || bytes.length > limits.file) throw new Error("Imagem maior que 7 MB ou vazia.");
  const img=useSharp(bytes);
  let info;
  try { info=await img.metadata(); } catch { throw new Error("Não consegui ler a imagem ou ela excede 20 megapixels."); }
  if (!formats.has(info.format) || (match && match[1].toLowerCase()!==info.format) || (info.pages||1)!==1)
    throw new Error("Use uma imagem estática PNG, JPEG ou WebP.");
  if (!info.width || !info.height || info.width*info.height>limits.pixels) throw new Error("Imagem maior que 20 megapixels.");
  const rotated=[5,6,7,8].includes(info.orientation);
  return {img:img.rotate(), w:rotated?info.height:info.width,h:rotated?info.width:info.height};
}

export function pixelArea(area,w,h) {
  const {x,y,w:dx,h:dy}=area;
  if (![x,y,dx,dy].every(Number.isFinite)||x<0||y<0||dx<=0||dy<=0||x+dx>1+1e-9||y+dy>1+1e-9)
    throw new Error("Seleção inválida: marque uma área dentro da imagem.");
  const left=Math.floor(x*w),top=Math.floor(y*h);
  if(left>=w||top>=h) throw new Error("Seleção fora da imagem.");
  const right=Math.min(w,Math.ceil((x+dx)*w)),bottom=Math.min(h,Math.ceil((y+dy)*h));
  return {left,top,width:right-left,height:bottom-top};
}

const messages={
  fundo:"O recorte ainda pode conter logos e textos.",
  logo:"O recorte preserva a imagem original; não remove fundo opaco.",
  frente:"O recorte não planifica a frente nem gera os arquivos separados.",
  costas:"O recorte não planifica as costas.",
  fundo_logo:"O recorte não separa o fundo, a logo e as informações.",
  textos_artes:"O recorte não separa automaticamente textos e ilustrações.",
  mangas:"O recorte não planifica mangas nem distingue direita de esquerda."
};

export async function cropPreview({operacao,imagem_base64,area}) {
  const {img,w,h}=await readSource(imagem_base64);
  if(operacao==="selecionar_area"&&!area)throw new Error("Marque uma área na imagem antes de extrair.");
  const box=area?pixelArea(area,w,h):null;
  const final=operacao==="selecionar_area";
  const notice=final?"Recorte da seleção em pixels nativos, sem apagar o branco da arte.":("Prévia de recorte. "+messages[operacao]+" Não é arte final de impressão.");
  const pipeline=box?img.extract(box):img;
  const png=await pipeline.keepIccProfile().png().toBuffer();
  if(png.length>limits.output)throw new Error("O PNG excede o limite de saída. Selecione uma área menor.");
  return {ok:true,filename:(final?"selecao":"previa_"+operacao)+".png",png_base64:png.toString("base64"),
    kind:final?"recorte_selecao":"previa",print_ready:false,notice,
    dimensions:{width:box?.width??w,height:box?.height??h}};
}

let exportInProgress=false;
export async function exportFlatPrint({imagem_base64,largura_cm,altura_cm,formato="jpeg"}) {
 if(exportInProgress) throw new Error("Já há uma exportação em andamento. Tente de novo em instantes.");
 exportInProgress=true;
 try {
  const {img,w,h}=await readSource(imagem_base64);
  const width=Math.round(largura_cm/2.54*300),height=Math.round(altura_cm/2.54*300);
  if(![width,height].every(n=>Number.isInteger(n)&&n>0&&n<=12000)||width*height>70_000_000) throw new Error("Medidas maiores que o limite de exportação.");
  if(Math.abs((w/h)/(width/height)-1)>.003) throw new Error("Proporção diferente da medida final. Ajuste a arte plana sem distorcer nem cortar partes essenciais.");
  const stats=await img.clone().stats();
  if(!stats.isOpaque) throw new Error("A arte de painel tem transparência; revise as margens sem preencher com branco.");
  const pipeline=img.resize(width,height,{fit:"cover",position:"centre",kernel:"lanczos3"}).keepIccProfile().withMetadata({density:300});
  const out=await(formato==="png"?pipeline.png({compressionLevel:6}):pipeline.jpeg({quality:95,chromaSubsampling:"4:4:4",optimiseCoding:false,progressive:false})).toBuffer();
  if(out.length>limits.output) throw new Error("Arquivo excede o limite de entrega. Se não precisar de PNG, tente JPEG.");
  const {width:actualW,height:actualH,density}=await sharp(out).metadata();
  if(actualW!==width||actualH!==height||density!==300)throw new Error("Tamanho ou DPI não foram confirmados.");
  return {ok:true,kind:"exportacao_dimensional",filename:"arte-plana-300dpi."+formato,
    image_base64:out.toString("base64"),mime_type:"image/"+formato,dimensions:{width,height,dpi:300},
    notice:"Dimensão e DPI verificados. Confira a fidelidade da arte com o original antes de imprimir."};
 } finally {exportInProgress=false;}
}
