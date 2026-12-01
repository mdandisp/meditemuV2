import React from "react";
import SearchWorkspace from "@/components/SearchWorkspace";
import medicalDataset from "@/data/medical_dataset.json";
import type { MedicalDocument } from "@/lib/types";

export default function HomePage() {
  // Halaman hanya membaca dokumen dan kategori. Semua operasi retrieval
  // (VSM, Boolean, BM25, preprocessing, X-Ray, evaluasi) dijalankan oleh Python API.
  const documents = medicalDataset as MedicalDocument[];
  const categories = Array.from(new Set(documents.map((document) => document.category))).sort();

  return (
    <SearchWorkspace
      initialDocuments={documents}
      categories={categories}
      defaultQuery="demam batuk"
    />
  );
}
