# DSTAK Financeiro · ambiente de testes

Esta aplicação é isolada. Não utiliza o banco, os usuários, as credenciais ou o serviço do OS DSTAK original. Nas contas de teste, use apenas clientes, valores, maquininhas e comprovantes fictícios. O sistema registra pagamentos; não movimenta dinheiro nem acessa bancos ou adquirentes.

## Primeiros passos

1. Entre como Master, selecione uma loja e abra **Administração**. Cadastre usuários, permissões, código individual e regras da loja.
2. Cadastre as faixas de preço em **Preços e catálogo** e os destinos em **Contas e maquininhas**.
3. Cadastre um cliente. Crie um orçamento, imprima ou converta em pedido. O orçamento respeita a validade e preserva o preço até expirar.
4. Abra o caixa antes de receber. Dentro de um pedido, selecione a OS vinculada para receber ou autorizar uma devolução. A devolução só gera saída ao confirmar sua realização no caixa aberto. **Pedido extra** cria outra OS dentro do mesmo pedido, com produção e entrega próprias.
5. Feche o turno com a contagem física. Em **Relatórios**, imprima o turno ou um período, ou selecione **Salvar como PDF** na janela de impressão. A via de produção é separada e não inclui valores em reais.

Perfis de produção não recebem dados financeiros das rotas de pedidos, exceto a porcentagem paga. Ações sensíveis são validadas no servidor. O código individual não aparece nos relatórios. Uma falta/sobra recebe uma observação sem modificar o saldo; hipóteses ficam restritas à gerência.

## Intercâmbio de teste com OS

O orçamento possui **Exportar dados de teste**. Um Master pode carregar um arquivo JSON em **Pedidos e produção → Importar OS de teste**. O destino aplica o catálogo da loja aos itens importados e mantém a referência do documento de origem para não duplicar a importação. Para converter um orçamento sem alterar o preço acordado, use **Abrir pedido** no próprio orçamento. Não existe sincronização ou escrita no sistema original.

## Executar localmente

```sh
cd financeiro_site
python -m venv .venv
. .venv/bin/activate
pip install 'Flask>=3.1,<4' gunicorn
export DSTAK_SESSION_KEY="$(python -c 'import secrets; print(secrets.token_hex(32))')"
read -rs DSTAK_BOOTSTRAP_TESTE
export DSTAK_BOOTSTRAP_TESTE
export DSTAK_INSECURE_LOCAL=1
export CASH_DB="$PWD/dstak-local.sqlite"
gunicorn app:app --bind 127.0.0.1:8000
```

O acesso inicial local é  `teste` / senha definida em  `DSTAK_BOOTSTRAP_TESTE`. Não exponha o modo HTTP local à internet. Na Render, preserve o cookie seguro e mantenha as chaves somente nas variáveis do serviço de testes.

**Persistência:** no serviço Render gratuito, o SQLite e os anexos são temporários e podem desaparecer no repouso, reinício ou deploy. Uma instalação local com  `CASH_DB` em disco durável pode manter e fazer backup dos dados de teste. Não migre dados reais para este serviço.

## Testes

Em  `financeiro_site`, execute  `python -m unittest -v` e  `node --check static/finance.js`. Os testes usam SQLite temporário e não se conectam ao Render nem ao sistema original.
