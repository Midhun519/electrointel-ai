const { createCanvas } = require('@napi-rs/canvas');
const fs = require('node:fs');
const canvas = createCanvas(1200, 600);
const ctx = canvas.getContext('2d');
ctx.fillStyle = 'white'; ctx.fillRect(0, 0, 1200, 600);
ctx.fillStyle = 'black'; ctx.font = '40px Arial';
['OCR demonstration datasheet', 'Part number: TEST123', 'Maximum voltage: 24 V', 'Current rating: 5 A'].forEach((s, i) => ctx.fillText(s, 60, 90 + i * 90));
const jpeg = canvas.toBuffer('image/jpeg');
const parts = [Buffer.from('%PDF-1.4\n')]; const offsets = [0];
function object(n, data) { offsets[n] = Buffer.concat(parts).length; parts.push(Buffer.from(`${n} 0 obj\n`), Buffer.isBuffer(data) ? data : Buffer.from(data), Buffer.from('\nendobj\n')); }
object(1, '<< /Type /Catalog /Pages 2 0 R >>');
object(2, '<< /Type /Pages /Kids [3 0 R] /Count 1 >>');
object(3, '<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 300] /Resources << /XObject << /Im0 4 0 R >> >> /Contents 5 0 R >>');
object(4, Buffer.concat([Buffer.from(`<< /Type /XObject /Subtype /Image /Width 1200 /Height 600 /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ${jpeg.length} >>\nstream\n`), jpeg, Buffer.from('\nendstream')]));
const drawing = 'q 600 0 0 300 0 0 cm /Im0 Do Q';
object(5, `<< /Length ${drawing.length} >>\nstream\n${drawing}\nendstream`);
const xref = Buffer.concat(parts).length;
parts.push(Buffer.from('xref\n0 6\n0000000000 65535 f \n' + offsets.slice(1).map(o => String(o).padStart(10, '0') + ' 00000 n \n').join('') + `trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`));
fs.writeFileSync('ocr-demo.pdf', Buffer.concat(parts));
