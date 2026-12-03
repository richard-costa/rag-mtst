# Endpoints HTTP

Os parâmetros, schemas de requisição/resposta e status codes de cada endpoint
são renderizados a partir do documento OpenAPI. As regras compartilhadas estão
em [convenções HTTP](http.md). Uma API em execução oferece a mesma referência,
com **Try it out** ativado, em `/docs`.

Os nomes das operações, os campos e as descrições exibidos abaixo vêm do schema
gerado pela API e permanecem em inglês.

<link rel="stylesheet" href="https://unpkg.com/swagger-ui-dist@5/swagger-ui.css">
<div id="swagger-ui"></div>
<script src="https://unpkg.com/swagger-ui-dist@5/swagger-ui-bundle.js"></script>
<script>
  SwaggerUIBundle({ url: "../../../reference/openapi.json", dom_id: "#swagger-ui", supportedSubmitMethods: [], docExpansion: "list", defaultModelsExpandDepth: 0 });
</script>
