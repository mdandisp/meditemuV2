import type { Metadata } from "next";
import CorpusExplorer from "@/components/CorpusExplorer";
import medicalDataset from "@/data/medical_dataset.json";
import type { MedicalDocument } from "@/lib/types";

export const metadata: Metadata = {
  title: "Struktur Database & Korpus 135 Dokumen | MediTemu",
  description:
    "Skema database terkurasi dan penjelajah dokumen medis MedlinePlus dengan tautan sumber."
};

export default async function KorpusPage({
  searchParams
}: {
  searchParams: Promise<{ doc?: string }>;
}) {
  const documents = medicalDataset as MedicalDocument[];
  const categories = Array.from(new Set(documents.map((document) => document.category))).sort();
  const resolved = await searchParams;

  return (
    <CorpusExplorer
      documents={documents}
      categories={categories}
      initialDocId={resolved?.doc}
    />
  );
}
