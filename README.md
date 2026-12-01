# MediTemu — Medical Information Retrieval System

MediTemu adalah aplikasi temu kembali informasi kesehatan berbasis korpus 135 topik MedlinePlus. Antarmuka menggunakan Next.js/React; preprocessing, indeks inverted, Boolean Retrieval, VSM TF-IDF-Cosine, BM25, X-Ray, dan evaluasi dijalankan oleh Python API.

## Status dataset dan sumber

File `src/data/medical_dataset.json` yang disertakan dalam paket ini sudah berisi **135 dokumen final** dari dataset yang diberikan: seluruh record memiliki `source_full_summary` asli (fragmen HTML) dan `source_full_summary_text` (turunan teks biasa tanpa tag HTML). Field asli dipertahankan untuk provenance; versi teks biasa dipakai oleh mesin IR dan UI agar markup HTML tidak ikut terindeks/ditampilkan. `src/data/corpus_manifest.json` mencatat jumlah dokumen, ID unik, sumber, snapshot, nama XML, dan checksum yang disediakan dalam dataset.

Full summary adalah ringkasan resmi pada topik MedlinePlus, bukan salinan penuh seluruh halaman web dan bukan artikel jurnal ilmiah. Data `source_full_summary` yang disediakan pengguna mencatat snapshot 2026-12-01 dan checksum XML. Paket ini mempertahankan metadata provenance tersebut; file ZIP XML asli tidak disertakan, sehingga checksum belum diverifikasi ulang terhadap ZIP sumber. Jika ingin mereproduksi snapshot dari nol, lihat prosedur builder di bawah.

MedlinePlus menjelaskan bahwa Health Topics XML memuat metadata topik, full summary, vocabulary, dan tautan terkait. Gunakan atribusi “Information source: MedlinePlus.gov” dan jangan menyiratkan bahwa MedlinePlus/NLM mendukung aplikasi ini. Lihat <https://medlineplus.gov/xml.html> dan <https://medlineplus.gov/xmldescription.html>.

### Membangun ulang korpus dari XML resmi (opsional)

Python 3.10 atau lebih baru, koneksi internet, dan ruang disk yang cukup diperlukan. Dari direktori root proyek:

```powershell
py -3 scripts/build_medlineplus_corpus.py
```

Builder menghasilkan `medical_dataset.json` dan `corpus_manifest.json` dari XML resmi. Jangan jalankan bila hanya ingin menggunakan dataset final yang sudah disertakan. Untuk rebuild dari snapshot tertentu, gunakan argumen `--xml` sesuai petunjuk script.

## Persyaratan

- Node.js 20 atau lebih baru.
- Python 3.10 atau lebih baru.
- Koneksi internet saat membangun ulang korpus dari XML resmi.
- Backend Python memakai standard library; tidak memerlukan `pip install`.

## Menjalankan aplikasi di Windows PowerShell

Buka dua terminal pada direktori root proyek.

**Terminal 1 — Python API**

```powershell
py -3 src/lib/meditemu_ir.py --serve
```

Periksa `http://127.0.0.1:8000/health`. Respons memuat jumlah dokumen dan `documents_with_full_source_summary`. Untuk korpus final, keduanya harus 135.

**Terminal 2 — Next.js**

```powershell
npm.cmd install
npm.cmd run dev
```

Buka `http://localhost:3000`.

Jika alamat backend berbeda, buat `.env.local` di root proyek:

```env
NEXT_PUBLIC_PYTHON_API_URL=http://127.0.0.1:8000
PYTHON_API_URL=http://127.0.0.1:8000
```

## Memeriksa kode dan korpus

```powershell
py -3 scripts/verify_ir.py
npm.cmd run verify
npm.cmd run build
```

`verify_ir.py` memeriksa bahwa minimal 100 dokumen memiliki ID unik, URL sumber unik, full summary asli, operasi preprocessing, Boolean, VSM, BM25, X-Ray, dan evaluasi. Perintah verifikasi final sengaja gagal bila dataset masih berupa seed tanpa `source_full_summary`. Opsi `--allow-seed` hanya untuk uji kode awal, bukan bukti dataset final. Jalankan build Next.js setelah data final dihasilkan.

## Endpoint Python

| Endpoint | Fungsi |
|---|---|
| `GET /health` | Status backend, jumlah dokumen, jumlah full summary |
| `GET /api/search?q=...&method=vsm&topk=10` | Pencarian VSM atau BM25 |
| `GET /api/search?q=...&method=boolean` | Boolean Retrieval |
| `GET /api/manual?q=...&doc_id=MED-016` | Rincian cosine similarity |
| `GET /api/preprocess?text=...` | Tahap preprocessing |
| `GET /api/evaluate` | Evaluasi 10 query untuk VSM, BM25, dan Boolean |

## Skema dan kebijakan pengindeksan

- Metadata Indonesia: `disease_name` (boost 2x), `symptoms` (boost 2x), `category`, dan `description`.
- Metadata sumber bahasa Inggris: `source_title`, `source_also_called`, `source_mesh_terms`, dan `source_full_summary`.
- Kanal Bahasa Indonesia menggunakan normalisasi/stemming konservatif proyek. Kanal sumber Inggris ditokenisasi tanpa stemmer Bahasa Indonesia agar kata Inggris tidak rusak.
- `precaution` dan `urgency_level` tidak dimasukkan ke indeks relevansi; keduanya adalah informasi pendukung/keamanan, bukan sinyal ranking.
- `source_excerpt` tetap menjadi kutipan singkat tampilan; jangan menyebutnya full text. `source_full_summary` adalah fragmen HTML sumber asli; `source_full_summary_text` adalah hasil ekstraksi teks yang digunakan indeks setelah tag HTML dibuang.

## Definisi model dan metrik

- **VSM**: TF mentah, IDF `log10(N/df) + 1`, TF-IDF, dan cosine similarity.
- **BM25**: `k1=1.5`, `b=0.75`, IDF positif `ln(1 + (N-df+0.5)/(df+0.5))`.
- **Boolean**: prioritas `NOT > AND > OR`; kata berdampingan menggunakan AND implisit. Boolean menghasilkan set, bukan ranking.
- **VSM/BM25**: Precision@5, Precision@10, Recall@10, F1@10, AP@10, dan MRR@10.
- **Boolean**: precision dan recall set terhadap keseluruhan hasil. Jangan menyebut hasil set Boolean sebagai Precision@10.

Relevance judgment harus diperiksa oleh anggota tim dan dijelaskan kriterianya. Jika penilaian hanya mencakup sebagian dokumen, Recall/MAP/MRR memiliki keterbatasan dan tidak boleh dianggap ukuran absolut. Setelah korpus diperbarui, hitung ulang seluruh metrik; angka evaluasi lama tidak otomatis berlaku.

## Batasan dan integritas sumber

1. `source_full_summary` adalah teks asli bahasa Inggris dari MedlinePlus XML. `disease_name`, `symptoms`, `description`, `precaution`, dan `category` adalah metadata Indonesia yang dikurasi tim dan bukan terjemahan verbatim sumber.
2. Korpus merupakan 135 topik/halaman informasi kesehatan publik, bukan 135 artikel jurnal ilmiah.
3. Satu record JSON merepresentasikan satu dokumen retrieval; JSON adalah format korpus, bukan server database relasional.
4. Stemmer Indonesia bersifat konservatif dan berbasis aturan; bukan pengganti stemmer morfologis penuh.
5. Skor BM25 bukan probabilitas atau persentase relevansi.
6. MediTemu adalah aplikasi edukasi pencarian informasi, bukan alat diagnosis atau pengganti konsultasi medis.
