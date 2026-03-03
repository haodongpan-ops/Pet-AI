import React, { useCallback } from 'react';
import { motion } from 'motion/react';
import { Upload, FileImage, CheckCircle2, Loader2, Clock } from 'lucide-react';
import { UploadedImage } from '../types';
import { cn } from '../utils/cn';

interface SidebarProps {
  images: UploadedImage[];
  onUpload: (files: FileList) => void;
  selectedId: string | null;
  onSelect: (id: string) => void;
}

export function Sidebar({ images, onUpload, selectedId, onSelect }: SidebarProps) {
  const handleDrop = useCallback(
    (e: React.DragEvent<HTMLDivElement>) => {
      e.preventDefault();
      if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
        onUpload(e.dataTransfer.files);
      }
    },
    [onUpload]
  );

  const handleDragOver = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
  };

  return (
    <motion.div
      initial={{ x: -300, opacity: 0 }}
      animate={{ x: 0, opacity: 1 }}
      className="w-80 h-full bg-zinc-900 border-r border-zinc-800 flex flex-col shrink-0"
    >
      <div className="p-4 border-b border-zinc-800">
        <h2 className="text-lg font-semibold text-zinc-100 flex items-center gap-2">
          <FileImage className="w-5 h-5 text-indigo-400" />
          Batch Manager
        </h2>
      </div>

      <div
        onDrop={handleDrop}
        onDragOver={handleDragOver}
        className="m-4 p-6 border-2 border-dashed border-zinc-700 rounded-xl bg-zinc-800/50 flex flex-col items-center justify-center text-zinc-400 hover:border-indigo-500 hover:bg-indigo-500/10 transition-colors cursor-pointer"
        onClick={() => document.getElementById('file-upload')?.click()}
      >
        <Upload className="w-8 h-8 mb-2 text-zinc-500" />
        <p className="text-sm text-center">Drag & drop images here or click to browse</p>
        <input
          id="file-upload"
          type="file"
          multiple
          accept="image/*"
          className="hidden"
          onChange={(e) => e.target.files && onUpload(e.target.files)}
        />
      </div>

      <div className="flex-1 overflow-y-auto p-4 space-y-3">
        {images.map((img) => (
          <div
            key={img.id}
            onClick={() => onSelect(img.id)}
            className={cn(
              "p-3 rounded-lg border cursor-pointer transition-all",
              selectedId === img.id
                ? "bg-zinc-800 border-indigo-500"
                : "bg-zinc-900 border-zinc-800 hover:border-zinc-700 hover:bg-zinc-800/50"
            )}
          >
            <div className="flex items-center gap-3">
              <div className="w-12 h-12 rounded bg-zinc-800 overflow-hidden shrink-0">
                <img src={img.previewUrl} alt="preview" className="w-full h-full object-cover" />
              </div>
              <div className="flex-1 min-w-0">
                <p className="text-sm font-medium text-zinc-200 truncate">{img.file.name}</p>
                <div className="flex items-center gap-2 mt-1">
                  {img.status === 'pending' && <Clock className="w-3 h-3 text-zinc-500" />}
                  {img.status === 'processing' && <Loader2 className="w-3 h-3 text-indigo-400 animate-spin" />}
                  {img.status === 'completed' && <CheckCircle2 className="w-3 h-3 text-emerald-400" />}
                  <span className="text-xs text-zinc-500 capitalize">{img.status}</span>
                </div>
              </div>
            </div>
            {img.status === 'processing' && (
              <div className="mt-3 h-1 w-full bg-zinc-800 rounded-full overflow-hidden">
                <div
                  className="h-full bg-indigo-500 transition-all duration-300"
                  style={{ width: `${img.progress}%` }}
                />
              </div>
            )}
          </div>
        ))}
      </div>
    </motion.div>
  );
}
