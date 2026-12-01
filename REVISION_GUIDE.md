# Panduan Revisi Dataset MediTemu — Full Summary MedlinePlus

## Yang berubah

1. `scripts/build_medlineplus_corpus.py` kini dapat menemukan dan mengunduh ZIP XML terbaru dari halaman resmi MedlinePlus tanpa perlu menentukan tanggal file.
2. Setiap dokumen dicocokkan dengan ID topik MedlinePlus yang unik; semua 135 ID harus ditemukan sebagai topik berbahasa Inggris.
3. `source_full_summary` menyimpan seluruh teks pada elemen XML `<full-summary>` tanpa pemotongan 290 karakter. `source_excerpt` tetap menjadi kutipan pendek untuk antarmuka.
4. Metadata XML tambahan ikut disimpan: bahasa, tanggal topik dibuat, deskripsi meta, sinonim `also-called`, istilah MeSH, grup, snapshot, nama file XML, SHA-256, dan waktu pengambilan.
5. `src/data/corpus_manifest.json` mencatat provenance, snapshot, URL unduhan, dan statistik korpus.
6. Mesin IR mengindeks teks Indonesia dan sumber Inggris secara terpisah. Teks Inggris tidak melewati stemmer Indonesia. Query dapat mencocokkan kedua bahasa.
7. UI korpus menjelaskan perbedaan konten sumber asli dan metadata Indonesia yang dikurasi, serta menyediakan tampilan full summary. Klaim lisensi “Public Domain” yang tidak diperlukan dihapus.
8. Endpoint `/health` melaporkan `documents_with_full_source_summary`.

## Status dataset pada paket revisi final

Paket revisi final ini sudah menggabungkan dataset terbaru berisi 135 dokumen dan full summary. `source_full_summary` mempertahankan fragmen HTML sumber; `source_full_summary_text` adalah hasil ekstraksi teks untuk indexing dan tampilan. Builder XML di bawah bersifat opsional untuk membangun ulang korpus dari snapshot sumber:

```powershell
py -3 scripts/build_medlineplus_corpus.py
```

Perintah tersebut mengunduh file resmi yang ditautkan MedlinePlus dan membangun ulang JSON. File lama tidak akan diganti jika mapping tidak lengkap atau ada full summary kosong. ZIP XML asli yang menjadi sumber snapshot 2026-12-01 tidak disertakan dalam paket ini; checksum yang tercatat berasal dari dataset yang diberikan dan belum diverifikasi ulang terhadap ZIP asli.

## Perintah setelah membangun dataset

```powershell
py -3 scripts/verify_ir.py
py -3 src/lib/meditemu_ir.py --eval
py -3 src/lib/meditemu_ir.py --serve
```

Di terminal lain:

```powershell
npm.cmd install
npm.cmd run build
npm.cmd run dev
```

## Cara membaca field korpus

| Field | Isi |
|---|---|
| `disease_name`, `symptoms`, `description`, `precaution`, `category` | Metadata Indonesia yang dikurasi kelompok |
| `source_full_summary` | Full summary asli bahasa Inggris dari MedlinePlus XML |
| `source_excerpt` | Cuplikan pendek dari full summary, hanya untuk preview |
| `source_also_called` | Sinonim resmi sumber |
| `source_mesh_terms` | Istilah Medical Subject Headings |
| `source_group_names` | Grup Health Topics di MedlinePlus |
| `source_xml_sha256` | Checksum file XML untuk identifikasi snapshot |
| `source_snapshot` | Tanggal snapshot pada file XML |

## Kriteria siap untuk pengumpulan

- [ ] `medical_dataset.json` memiliki minimal 100 dokumen.
- [ ] `doc_id`, `medlineplus_topic_id`, dan `source_url` unik pada korpus ini.
- [ ] Semua dokumen memiliki `source_full_summary` yang tidak kosong.
- [ ] `corpus_manifest.json` tersedia.
- [ ] `/health` menunjukkan 135 dokumen dan 135 full summaries (atau angka aktual setelah proses builder).
- [ ] Hasil VSM/BM25/Boolean dan seluruh metrik dihitung ulang dari korpus yang sudah diperbarui.
- [ ] Laporan menyatakan bahwa dokumen merupakan topik informasi kesehatan publik, bukan artikel jurnal.
- [ ] Atribusi MedlinePlus diberikan dan aplikasi tidak menyiratkan dukungan/endorsement NLM.
