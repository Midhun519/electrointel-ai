import { getDocument, GlobalWorkerOptions } from 'pdfjs-dist';
import pdfWorker from 'pdfjs-dist/build/pdf.worker.min.mjs?url';
import { createWorker } from 'tesseract.js';

GlobalWorkerOptions.workerSrc = pdfWorker;

export async function scanPages(file: File, progress: (message: string) => void): Promise<Record<string, string>> {
  const loading = getDocument({ data: await file.arrayBuffer() });
  const pdf = await loading.promise;
  let worker: Awaited<ReturnType<typeof createWorker>> | undefined;
  const results: Record<string, string> = {};
  try {
    let scanned = 0;
    for (let number = 1; number <= pdf.numPages; number++) {
      const page = await pdf.getPage(number);
      const content = await page.getTextContent();
      if (content.items.some(item => 'str' in item && item.str.trim())) continue;
      if (++scanned > 20) throw new Error('Scanned PDFs are limited to 20 OCR pages.');
      progress(`Reading scanned page ${number} of ${pdf.numPages}…`);
      worker ??= await createWorker('eng');
      const viewport = page.getViewport({ scale: 3 });
      const canvas = document.createElement('canvas');
      canvas.width = viewport.width; canvas.height = viewport.height;
      await page.render({ canvas, viewport }).promise;
      results[String(number)] = (await worker.recognize(canvas)).data.text.trim();
      canvas.width = canvas.height = 0;
      if (!results[String(number)]) throw new Error(`No text was recognized on page ${number}. Try a clearer scan.`);
    }
    return results;
  } finally {
    await worker?.terminate();
    await loading.destroy();
  }
}
