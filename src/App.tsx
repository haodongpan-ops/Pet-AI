/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React, { useState, useCallback } from 'react';
import { Sidebar } from './components/Sidebar';
import { Viewer } from './components/Viewer';
import { Dashboard } from './components/Dashboard';
import { PdfModal } from './components/PdfModal';
import { UploadedImage, ViewMode } from './types';
import { generateMockResult } from './utils/mockData';
import { FileText, Layers, Eye, Activity } from 'lucide-react';
import { cn } from './utils/cn';

export default function App() {
  const [images, setImages] = useState<UploadedImage[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [viewMode, setViewMode] = useState<ViewMode>('original');
  const [isPdfModalOpen, setIsPdfModalOpen] = useState(false);

  const handleUpload = useCallback((files: FileList) => {
    const newImages: UploadedImage[] = Array.from(files).map((file) => ({
      id: Math.random().toString(36).substring(7),
      file,
      previewUrl: URL.createObjectURL(file),
      status: 'pending',
      progress: 0,
    }));

    setImages((prev) => [...prev, ...newImages]);

    if (!selectedId && newImages.length > 0) {
      setSelectedId(newImages[0].id);
    }

    // Simulate processing
    newImages.forEach((img) => {
      setTimeout(() => {
        setImages((prev) =>
          prev.map((p) => (p.id === img.id ? { ...p, status: 'processing' } : p))
        );

        let progress = 0;
        const interval = setInterval(() => {
          progress += Math.random() * 20;
          if (progress >= 100) {
            clearInterval(interval);
            // Get image dimensions for mock data
            const imgElement = new Image();
            imgElement.src = img.previewUrl;
            imgElement.onload = () => {
              const result = generateMockResult(imgElement.width || 1920, imgElement.height || 1080);
              setImages((prev) =>
                prev.map((p) =>
                  p.id === img.id
                    ? { ...p, status: 'completed', progress: 100, result }
                    : p
                )
              );
            };
          } else {
            setImages((prev) =>
              prev.map((p) =>
                p.id === img.id ? { ...p, progress: Math.min(progress, 99) } : p
              )
            );
          }
        }, 500);
      }, Math.random() * 1000); // Random start delay
    });
  }, [selectedId]);

  const selectedImage = images.find((img) => img.id === selectedId) || null;

  return (
    <div className="h-screen w-full bg-zinc-950 text-zinc-100 flex overflow-hidden font-sans">
      <Sidebar
        images={images}
        onUpload={handleUpload}
        selectedId={selectedId}
        onSelect={setSelectedId}
      />

      <div className="flex-1 flex flex-col min-w-0">
        {/* Top Action Panel */}
        <header className="h-16 bg-zinc-900 border-b border-zinc-800 flex items-center justify-between px-6 shrink-0">
          <div className="flex items-center gap-4 bg-zinc-950 p-1 rounded-lg border border-zinc-800">
            <button
              onClick={() => setViewMode('original')}
              className={cn(
                "px-4 py-1.5 rounded-md text-sm font-medium flex items-center gap-2 transition-colors",
                viewMode === 'original' ? "bg-zinc-800 text-zinc-100" : "text-zinc-400 hover:text-zinc-200"
              )}
            >
              <Eye className="w-4 h-4" />
              Original
            </button>
            <button
              onClick={() => setViewMode('wbc')}
              className={cn(
                "px-4 py-1.5 rounded-md text-sm font-medium flex items-center gap-2 transition-colors",
                viewMode === 'wbc' ? "bg-zinc-800 text-zinc-100" : "text-zinc-400 hover:text-zinc-200"
              )}
            >
              <Layers className="w-4 h-4" />
              WBC Annotation
            </button>
            <button
              onClick={() => setViewMode('rbc')}
              className={cn(
                "px-4 py-1.5 rounded-md text-sm font-medium flex items-center gap-2 transition-colors",
                viewMode === 'rbc' ? "bg-zinc-800 text-zinc-100" : "text-zinc-400 hover:text-zinc-200"
              )}
            >
              <Activity className="w-4 h-4" />
              RBC Density
            </button>
          </div>

          <button
            onClick={() => setIsPdfModalOpen(true)}
            disabled={images.filter(i => i.status === 'completed').length === 0}
            className="flex items-center gap-2 px-4 py-2 bg-indigo-600 hover:bg-indigo-700 disabled:bg-zinc-800 disabled:text-zinc-500 text-white rounded-lg text-sm font-medium transition-colors"
          >
            <FileText className="w-4 h-4" />
            Export PDF Report
          </button>
        </header>

        {/* Main Viewer Area */}
        <Viewer image={selectedImage} viewMode={viewMode} />

        {/* Bottom Dashboard */}
        <Dashboard images={images} selectedImage={selectedImage} />
      </div>

      <PdfModal
        isOpen={isPdfModalOpen}
        onClose={() => setIsPdfModalOpen(false)}
        images={images}
      />
    </div>
  );
}
