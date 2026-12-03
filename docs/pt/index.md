# Documentação do RAG-MTST

Esta documentação é destinada a desenvolvedores que integram ou operam o
RAG-MTST. Para usar a CLI, inicie o PostgreSQL e o worker de ingestão.

O software está em pré-lançamento e foi projetado para chamadas confiáveis à
API. As fontes são agrupadas em coleções, mas uma única chave de API compartilhada
permite acessar todas elas. Consulte [segurança e privacidade](concepts/security.md)
antes de implantar o serviço.

- [Início rápido](get-started/quickstart.md): indexe, busque e faça perguntas pela CLI.
- [Modelo de dados e ciclo de vida](concepts/data-model.md): coleções, fontes,
  jobs, conversas e exclusão.
- [Guias](guides/ingest.md): ingestão, busca, conversas, provedores e
  implantação, com exemplos de CLI, HTTP e Python.
- [Convenções HTTP](reference/http.md) e
  [referência de endpoints](reference/endpoints.md).

Opcional: demo no navegador (`demo/README.md`).
