# Third-party material

| What | Where | Source and license |
| --- | --- | --- |
| 75 synthetic sales calls used for tests | [data/external](data/external) | [Zime GTM skills](https://github.com/zime-ai/zime-gtm-skills), MIT. [License](data/external/LICENSE-zime.txt), [exact files](data/external/manifest.json) |
| Word vectors, cut to 24 dimensions | [data/word_vectors.json](data/word_vectors.json) | [wink-embeddings-sg-100d](https://github.com/winkjs/wink-embeddings-sg-100d) 1.1.0, MIT, made from [GloVe](https://nlp.stanford.edu/projects/glove/) |
| Archivo and Newsreader typefaces | [web/fonts](web/fonts) | [SIL Open Font License](web/fonts/OFL.txt) |

The MCP server uses the official [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) (MIT). The browser tests use Playwright (Apache 2.0) and axe-core (MPL 2.0). Neither ships with the page.
