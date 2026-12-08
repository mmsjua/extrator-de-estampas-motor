import express from "express";
import fs from "node:fs";
import { cropPreview, exportFlatPrint, readSource } from "./image-processing.js";
import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StreamableHTTPServerTransport } from "@modelcontextprotocol/sdk/server/streamableHttp.js";
import { z } from "zod";

const app = express();
app.use(express.json({limit:"16mb"}));
const html = fs.readFileSync(new URL("./widget.html",import.meta.url),"utf8");
const ops=["fundo","logo","frente","costas","fundo_logo","textos_artes","mangas","nova_imagem","selecionar_area"];
async function processImage(input){
 try {
  if(input.operacao==="nova_imagem")return {structuredContent:{ok:true,message:"Escolha outra imagem."},content:[{type:"text",text:"Escolha outra imagem."}]};
  const result=await cropPreview(input);
  return {structuredContent:result,content:[{type:"text",text:result.notice}]};
 } catch(e) {
  return {isError:true,structuredContent:{ok:false,error:e.message},content:[{type:"text",text:"Erro: "+e.message}]};
 }
}
function makeServer(){
 const s=new McpServer({name:"extrator-de-estampas",version:"0.4.2"});
 s.resource("painel","ui://extrator/painel.html",async()=>({contents:[{uri:"ui://extrator/painel.html",mimeType:"text/html+skybridge",text:html}]}));
 s.tool("abrir_extrator","Abre painel interativo do Extrator de Estampas com 9 botões e upload.",{},async()=>({content:[{type:"text",text:"Painel de extração disponível."}],_meta:{"openai/outputTemplate":"ui://extrator/painel.html"}}));
 s.tool("processar_estampa","Recorta os pixels originais sem apagar branco. Somente Selecionar área entrega o recorte solicitado; as outras operações retornam prévias, não extrações finais.",{
 operacao:z.enum(ops),imagem_base64:z.string().max(12_000_000),
 area:z.object({x:z.number().min(0).max(1),y:z.number().min(0).max(1),w:z.number().min(0).max(1),h:z.number().min(0).max(1)}).optional()
 },processImage);
 s.tool("exportar_arte_plana","Ajusta e verifica 300 DPI de arte retangular opaca já planificada e conferida. Não use com foto, recorte de camisa, mockup ou elemento transparente; não faz extração.",{
 imagem_base64:z.string().max(12_000_000),
 largura_cm:z.number().positive(),altura_cm:z.number().positive(),
 formato:z.enum(["jpeg","png"]).optional()
 },async(input)=>{
  try{const data=await exportFlatPrint(input);return {structuredContent:data,content:[{type:"text",text:data.notice}]};}
  catch(e){return {isError:true,structuredContent:{ok:false,error:e.message},content:[{type:"text",text:e.message}]};}
 });
 return s;
}
app.get("/health",(_,res)=>res.json({ok:true,version:"0.4.2",image_processing:"native_png_crop",ai_generation:false}));
app.get("/",(_,res)=>res.type("text").send("Extrator de Estampas MCP: conecte /mcp ao ChatGPT."));
app.use((req,res,next)=>{res.setHeader("Access-Control-Allow-Origin","https://mmsjua.github.io");res.setHeader("Access-Control-Allow-Methods","POST, OPTIONS");res.setHeader("Access-Control-Allow-Headers","Content-Type");if(req.method==="OPTIONS")return res.sendStatus(204);next()});
app.post("/api/processar",async(req,res)=>{try{const {operacao,imagem_base64,area}=req.body||{};if(!ops.includes(operacao)||typeof imagem_base64!=="string")return res.status(400).json({ok:false,error:"Operação ou imagem inválida"});const result=await processImage({operacao,imagem_base64,area});const data=result.structuredContent||{};res.status(data.ok?200:422).json(data)}catch(e){res.status(500).json({ok:false,error:String(e.message||e)})}});

const aiPrompts={
 fundo:"Extraia somente a padronagem de fundo da camisa da imagem de referência. Produza arte plana retangular para impressão, vista frontal, sem mockup, tecido, gola, costuras, dobras, sombras, logos, brasões, textos ou números. Preserve exatamente cores, motivos e disposição verificáveis. Não invente elementos nas partes ocultas. Imagem de alta nitidez.",
 logo:"Isole apenas a logomarca principal presente na camisa de referência. Preserve rigorosamente grafia, acentos, símbolos, cores, proporções e traços. Fundo transparente. Não redesenhe criativamente nem invente detalhes ilegíveis. Enquadramento justo, sem margem vazia.",
 frente:"Reproduza a arte plana da frente da camisa para impressão, sem corpo, gola, costuras, dobras, tecido ou perspectiva. Preserve fundo, logos e textos da referência nas posições verificáveis. Não invente letras ou detalhes ocultos.",
 costas:"Reproduza somente a arte plana das costas da camisa para impressão, sem mockup, tecido, costuras ou perspectiva. Preserve fielmente padronagem, letras, cores e logos visíveis; não invente elementos.",
 fundo_logo:"Extraia a padronagem plana de fundo da camisa, sem logomarcas nem textos. Preserve cores e motivos verificáveis. Não invente detalhes escondidos.",
 textos_artes:"Isole as letras e ilustrações da estampa da camisa, sem padronagem de fundo ou tecido. Fundo transparente. Preserve exatamente grafia, formas, proporções e cores visíveis, sem inventar.",
 mangas:"Reproduza a arte plana da manga visível na referência, sem tecido, costuras, perspectiva ou dobras. Preserve somente os elementos confirmados."
};
const paidApiEnabled=()=>process.env.EXTRATOR_ENABLE_PAID_AI==="true"&&Boolean(process.env.OPENAI_API_KEY);
app.get("/api/ai-status",(_,res)=>res.json({configured:paidApiEnabled(),model:process.env.OPENAI_IMAGE_MODEL||"gpt-image-1",requiresSeparateApiBilling:true}));
app.post("/api/ai-extract",async(req,res)=>{
 try{
  const {operacao,imagem_base64}=req.body||{};
  if(!Object.hasOwn(aiPrompts,operacao)||typeof imagem_base64!=="string")return res.status(400).json({ok:false,error:"Operação ou imagem inválida"});
  if(!paidApiEnabled())return res.status(503).json({ok:false,error:"A extração por API paga está desativada. Use o fluxo de extração no ChatGPT."});
  let png;
  try { const {img}=await readSource(imagem_base64); png=await img.png().toBuffer(); }
  catch(e){return res.status(422).json({ok:false,error:e.message});}
  const form=new FormData();
  form.append("model",process.env.OPENAI_IMAGE_MODEL||"gpt-image-1");
  form.append("image",new Blob([png],{type:"image/png"}),"referencia.png");
  form.append("prompt",aiPrompts[operacao]+" Não afirme fidelidade perfeita onde a referência é insuficiente.");
  form.append("size","1024x1536");
  form.append("quality","high");
  const controller=new AbortController();const timer=setTimeout(()=>controller.abort(),180000);
  let response;try{response=await fetch("https://api.openai.com/v1/images/edits",{method:"POST",headers:{Authorization:"Bearer "+process.env.OPENAI_API_KEY},body:form,signal:controller.signal})}finally{clearTimeout(timer)}
  const data=await response.json();
  if(!response.ok)return res.status(502).json({ok:false,error:data.error?.message||"Falha no serviço de IA"});
  const b64=data.data?.[0]?.b64_json;
  if(!b64)return res.status(502).json({ok:false,error:"A API não retornou imagem"});
  return res.json({ok:true,filename:operacao+"_ia.png",png_base64:b64,notice:"Resultado gerado por IA. Compare grafia, símbolos e detalhes com a foto original antes de imprimir. Não é SVG vetorial."});
 }catch(e){return res.status(500).json({ok:false,error:e.name==="AbortError"?"Tempo limite de processamento de IA":String(e.message||e)})}
});

app.post("/mcp",async(req,res)=>{const s=makeServer();const t=new StreamableHTTPServerTransport({sessionIdGenerator:undefined});res.on("close",()=>{t.close();s.close()});try{await s.connect(t);await t.handleRequest(req,res,req.body)}catch(e){if(!res.headersSent)res.status(500).json({error:String(e)})}});
app.listen(process.env.PORT||3000,"0.0.0.0",()=>console.log("MCP pronto"));
