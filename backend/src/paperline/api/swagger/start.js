// A file of its own, because the content policy allows no inline script.
window.SwaggerUIBundle({
  url: '/api/openapi.json',
  dom_id: '#swagger-ui',
  deepLinking: true,
  // Otherwise the page asks a public server whether the description is valid.
  validatorUrl: null,
})
