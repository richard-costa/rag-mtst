# Extração e indexação

Esta página explica como os arquivos enviados são extraídos, divididos em
chunks e preparados para busca. As regras de identidade, reutilização e reindex
de fontes estão no [modelo de dados](data-model.md#sources-and-identity).

## Métodos de extração e regras de reutilização {#extraction-methods-and-reuse-rules}

Arquivos com os mesmos bytes não garantem, por si só, a reutilização de um índice
existente. Os metadados de cada chunk incluem um [perfil de extração](../reference/glossary.md#extraction-profile):
método e formato usados, parser ou mecanismo de conversão e sua versão (ou a
política de decodificação), além do modelo, endpoint e configurações de extração
visual. Se os perfis estiverem ausentes ou forem diferentes entre os chunks de
uma fonte, é necessário fazer reindex. O sistema não reutiliza esse índice sem
avisar. Consulte [reindex](data-model.md#reindexing).

O parser padrão lê arquivos de texto e Markdown diretamente e usa o AnyDoc para
extrair texto de PDFs, DOCX e PPTX. Se o parsing falhar, o sistema não muda
automaticamente para extração visual. PDFs digitalizados que precisam de
reconhecimento óptico de caracteres (OCR) são rejeitados; solicite a extração
visual explicitamente.

Na extração visual solicitada explicitamente, o Poppler renderiza cada página do
PDF e um modelo selecionado a transcreve. Documentos do Office passam primeiro
pela conversão para PDF do unoserver. Páginas em branco e números de páginas ou
slides na ordem original são preservados. Um trecho curto da página anterior
pode orientar a continuação, mas não serve como evidência da página atual. O
structured output valida o formato dos dados, não a precisão da transcrição ou
dos títulos.

A saída do parser nativo não fornece números confiáveis de páginas ou slides;
por isso, o sistema não os inventa. A transcrição visual fornece registros de
páginas conhecidas. A conversão de layout e a visão computacional ainda podem
perder informações; a precisão em digitalizações, gráficos, tabelas e layouts de
arquivos do Office não foi determinada. Consulte [formatos e limites](../reference/limits.md).

## Chunking e preparação de embeddings {#chunking-and-embedding-preparation}

O Markdown é dividido em blocos e seções de títulos, depois agrupado até atingir
um limite flexível de palavras (180 por padrão), incluindo o contexto dos
títulos. Seções distintas não são combinadas. O agrupamento de blocos adjacentes
vem ativado por padrão. Textos longos são divididos por sentença e depois por
palavra; listas são divididas entre itens de primeiro nível. Itens individuais,
tabelas e blocos de código cercados podem ultrapassar o limite estrutural.

Cada chunk registra o caminho dos títulos Markdown e o intervalo de linhas do
texto extraído como [provenance](../reference/glossary.md#provenance). Um título
pode ser acrescentado como contexto, mas permanece separado do texto do corpo e
do intervalo de linhas correspondente. Quando há registros de páginas,
`source_pages` registra o tipo e as posições inicial e final do corpo, com
`scope="body"`. O agrupamento pode atravessar páginas em branco; títulos herdados
não indicam essas páginas como evidência.

Antes de enviar texto a um modelo local de embeddings, o sistema conta os
[tokens](../reference/glossary.md#token), incluindo os tokens especiais e o
prompt do modelo. Se o texto ultrapassar o limite, é dividido em partes
consecutivas, inclusive dentro de tabelas ou blocos de código. A concatenação
das partes reconstrói o chunk original. Cada parte registra o chunk de origem e
os offsets em caracteres: o início é incluído e o offset final aponta para a
posição logo após a parte. Chamadas locais diretas e consultas que ultrapassam o
limite falham antes da inferência. Os limites de entrada de provedores
hospedados não são aplicados localmente.

Os estados e as etapas dos jobs estão descritos em
[jobs de ingestão](data-model.md#ingestion-jobs); a execução e a limpeza do
worker estão em [arquitetura interna](../contributing/internals.md#ingestion-guarantees).