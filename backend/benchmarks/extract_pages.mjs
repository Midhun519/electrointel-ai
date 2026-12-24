import { readFile, writeFile } from 'node:fs/promises';
import { basename } from 'node:path';
import { getDocument } from '../../frontend/node_modules/pdfjs-dist/legacy/build/pdf.mjs';
for (const path of process.argv.slice(2)) {
  const loading = getDocument({data: new Uint8Array(await readFile(path)), useSystemFonts: true});
  const pdf = await loading.promise;
  const pages = [];
  for (let n = 1; n <= pdf.numPages; n++) {
    const content = await (await pdf.getPage(n)).getTextContent();
    pages.push({page: n, text: content.items.filter(i => 'str' in i).map(i => i.str).join(' ')});
  }
  await writeFile(`${path}.pages.json`, JSON.stringify(pages));
  console.log(basename(path), pdf.numPages, pages[0].text.slice(0, 110));
  await loading.destroy();
}
