import React from 'react';
import { motion, AnimatePresence } from 'motion/react';
import { X, Download, FileText } from 'lucide-react';
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Cell } from 'recharts';
import { UploadedImage } from '../types';

interface PdfModalProps {
  isOpen: boolean;
  onClose: () => void;
  images: UploadedImage[];
}

const COLORS = {
  Neutrophil: '#a855f7',
  Lymphocyte: '#3b82f6',
  Monocyte: '#22c55e',
  Reticulocyte: '#f59e0b',
};

export function PdfModal({ isOpen, onClose, images }: PdfModalProps) {
  const completedImages = images.filter(img => img.status === 'completed' && img.result);
  
  let totalWbc = { Neutrophil: 0, Lymphocyte: 0, Monocyte: 0, Reticulocyte: 0 };
  completedImages.forEach(img => {
    totalWbc.Neutrophil += img.result!.wbcCounts.Neutrophil;
    totalWbc.Lymphocyte += img.result!.wbcCounts.Lymphocyte;
    totalWbc.Monocyte += img.result!.wbcCounts.Monocyte;
    totalWbc.Reticulocyte += img.result!.wbcCounts.Reticulocyte;
  });

  const chartData = [
    { name: 'Neutrophil', count: totalWbc.Neutrophil, color: COLORS.Neutrophil },
    { name: 'Lymphocyte', count: totalWbc.Lymphocyte, color: COLORS.Lymphocyte },
    { name: 'Monocyte', count: totalWbc.Monocyte, color: COLORS.Monocyte },
    { name: 'Reticulocyte', count: totalWbc.Reticulocyte, color: COLORS.Reticulocyte },
  ];

  const allAlerts = Array.from(new Set(completedImages.flatMap(img => img.result!.alerts)));

  return (
    <AnimatePresence>
      {isOpen && (
        <>
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 bg-black/80 backdrop-blur-sm z-40"
            onClick={onClose}
          />
          <motion.div
            initial={{ opacity: 0, y: 50, scale: 0.95 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 20, scale: 0.95 }}
            className="fixed inset-4 md:inset-10 bg-zinc-100 rounded-2xl shadow-2xl z-50 overflow-hidden flex flex-col"
          >
            {/* Header */}
            <div className="bg-zinc-900 text-zinc-100 p-4 flex items-center justify-between shrink-0">
              <div className="flex items-center gap-2">
                <FileText className="w-5 h-5 text-indigo-400" />
                <h2 className="font-semibold">Diagnostic Report Preview</h2>
              </div>
              <div className="flex items-center gap-2">
                <button className="flex items-center gap-2 px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white rounded-lg text-sm font-medium transition-colors">
                  <Download className="w-4 h-4" />
                  Download PDF
                </button>
                <button onClick={onClose} className="p-2 hover:bg-zinc-800 rounded-lg transition-colors">
                  <X className="w-5 h-5" />
                </button>
              </div>
            </div>

            {/* PDF Content Mock */}
            <div className="flex-1 overflow-y-auto p-8 bg-zinc-100 text-zinc-900">
              <div className="max-w-4xl mx-auto bg-white p-12 shadow-sm min-h-full">
                {/* Clinic Header */}
                <div className="border-b-2 border-zinc-800 pb-6 mb-8 flex justify-between items-end">
                  <div>
                    <h1 className="text-3xl font-serif font-bold text-zinc-900">PetBlood-AI</h1>
                    <p className="text-zinc-500 mt-1">Automated Hematology Analysis Report</p>
                  </div>
                  <div className="text-right text-sm text-zinc-600">
                    <p>Date: {new Date().toLocaleDateString()}</p>
                    <p>Report ID: PB-{Math.floor(Math.random() * 100000)}</p>
                  </div>
                </div>

                {/* Patient Info */}
                <div className="grid grid-cols-2 gap-8 mb-8">
                  <div>
                    <h3 className="text-sm font-bold uppercase tracking-wider text-zinc-400 mb-2">Patient Information</h3>
                    <div className="bg-zinc-50 p-4 rounded border border-zinc-200">
                      <p><strong>Name:</strong> Bella (Mock)</p>
                      <p><strong>Species:</strong> Canine</p>
                      <p><strong>Breed:</strong> Golden Retriever</p>
                      <p><strong>Age:</strong> 4 Years</p>
                    </div>
                  </div>
                  <div>
                    <h3 className="text-sm font-bold uppercase tracking-wider text-zinc-400 mb-2">Analysis Summary</h3>
                    <div className="bg-zinc-50 p-4 rounded border border-zinc-200">
                      <p><strong>FOVs Analyzed:</strong> {completedImages.length}</p>
                      <p><strong>Total WBC Counted:</strong> {chartData.reduce((acc, curr) => acc + curr.count, 0)}</p>
                      <p><strong>Avg RBC Density:</strong> Normal</p>
                      <p><strong>Platelet Est:</strong> Adequate</p>
                    </div>
                  </div>
                </div>

                {/* WBC Differential */}
                <div className="mb-8">
                  <h3 className="text-sm font-bold uppercase tracking-wider text-zinc-400 mb-4">WBC Differential (Absolute & %)</h3>
                  <div className="h-64 bg-zinc-50 border border-zinc-200 p-4 rounded">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={chartData} layout="vertical" margin={{ top: 5, right: 30, left: 40, bottom: 5 }}>
                        <XAxis type="number" />
                        <YAxis dataKey="name" type="category" width={100} tick={{ fontSize: 12 }} />
                        <Tooltip cursor={{fill: 'transparent'}} />
                        <Bar dataKey="count" radius={[0, 4, 4, 0]}>
                          {chartData.map((entry, index) => (
                            <Cell key={`cell-${index}`} fill={entry.color} />
                          ))}
                        </Bar>
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </div>

                {/* Pathological Findings */}
                <div className="mb-8">
                  <h3 className="text-sm font-bold uppercase tracking-wider text-zinc-400 mb-2">Pathological Findings</h3>
                  <div className="bg-red-50 border border-red-100 p-4 rounded text-red-900">
                    {allAlerts.length > 0 ? (
                      <ul className="list-disc pl-5 space-y-1">
                        {allAlerts.map((alert, i) => <li key={i}>{alert}</li>)}
                      </ul>
                    ) : (
                      <p>No significant abnormalities detected in the analyzed fields.</p>
                    )}
                  </div>
                </div>

                {/* FOV Gallery */}
                <div className="mb-12">
                  <h3 className="text-sm font-bold uppercase tracking-wider text-zinc-400 mb-4">Analyzed Fields of View</h3>
                  <div className="grid grid-cols-3 gap-4">
                    {completedImages.slice(0, 6).map(img => (
                      <div key={img.id} className="border border-zinc-200 p-1 rounded">
                        <img src={img.previewUrl} alt="FOV" className="w-full aspect-square object-cover rounded-sm" />
                        <p className="text-xs text-center mt-1 text-zinc-500 truncate">{img.file.name}</p>
                      </div>
                    ))}
                  </div>
                </div>

                {/* Signature */}
                <div className="mt-16 pt-8 border-t border-zinc-200 flex justify-end">
                  <div className="text-center w-64">
                    <div className="border-b border-zinc-400 h-12 mb-2"></div>
                    <p className="text-sm font-bold text-zinc-800">Veterinary Pathologist</p>
                    <p className="text-xs text-zinc-500">License No. _________</p>
                  </div>
                </div>
              </div>
            </div>
          </motion.div>
        </>
      )}
    </AnimatePresence>
  );
}
