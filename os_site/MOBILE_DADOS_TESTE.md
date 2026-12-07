# DSTAK Mobile — cópia segura de OS

A branch `dstak-os-mobile-app-teste` é isolada. Nenhum acesso ao banco original é feito por este procedimento.

## Estado
- Interface mobile inicial implementada em `/mobile`.
- Importador offline de snapshot JSON criado em `importar_os_teste.py`.
- **Ainda não há cópia real dos pedidos, integração online ou APK validado.**

## Cópia de dados
1. Obter exportação autorizada, em modo somente leitura, da base original. Não alterar esquema, credenciais nem registros de produção.
2. Gerar JSON com as coleções `stores`, `users`, `orders`, `payments`. A tabela de OS do código atual inclui a arte no campo `art` e pagamentos em `payments`.
3. Executar `python os_site/importar_os_teste.py copia_os.json /local/isolado/os-teste.sqlite`. O destino **não pode existir**.
4. Conferir contagens, vínculos loja/OS/pagamentos, arte, dados e permissões. Não publicar o JSON ou SQLite no repositório, nem expor dados pessoais.
5. Integrar o banco de testes ao app apenas depois de adaptar o formato e validar as permissões.

## Atenção
O importador produz um arquivo SQLite de estágio e **não** migra diretamente para as tabelas Flask-SQLAlchemy, não substitui o banco original e não habilita sincronização bidirecional. Para sincronização em tempo real, será necessária uma integração autenticada com a API/base autorizada e testes de conflitos e segurança antes de qualquer conexão com produção.
