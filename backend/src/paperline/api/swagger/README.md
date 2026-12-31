`swagger-ui-bundle.js` and `swagger-ui.css` are copies from the npm package `swagger-ui-dist` 5.36.0
([Apache-2.0](LICENSE)), without the comment that points to the source map. They are here so that
`/api/docs` needs no other server. To update them, run `npm pack swagger-ui-dist` and copy both files.
