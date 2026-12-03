# HTTP endpoints

Every endpoint's parameters, request and response schemas, and status codes,
rendered from the OpenAPI document; shared rules are in
[HTTP conventions](http.md). A running API serves the same reference, with
"Try it out" enabled, at `/docs`.

<link rel="stylesheet" href="https://unpkg.com/swagger-ui-dist@5/swagger-ui.css">
<div id="swagger-ui"></div>
<script src="https://unpkg.com/swagger-ui-dist@5/swagger-ui-bundle.js"></script>
<script>
  SwaggerUIBundle({ url: "../openapi.json", dom_id: "#swagger-ui", supportedSubmitMethods: [], docExpansion: "list", defaultModelsExpandDepth: 0 });
</script>
