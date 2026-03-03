import React, { useEffect, useRef } from 'react';
import { UploadedImage, ViewMode } from '../types';

interface ViewerProps {
  image: UploadedImage | null;
  viewMode: ViewMode;
}

const WBC_COLORS = {
  Neutrophil: '#a855f7', // Purple
  Lymphocyte: '#3b82f6', // Blue
  Monocyte: '#22c55e',   // Green
  Reticulocyte: '#f59e0b', // Amber
};

export function Viewer({ image, viewMode }: ViewerProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!image || !canvasRef.current || !containerRef.current) return;

    const canvas = canvasRef.current;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const imgElement = new Image();
    imgElement.src = image.previewUrl;
    
    imgElement.onload = () => {
      // Set canvas size to match container while maintaining aspect ratio
      const container = containerRef.current!;
      const containerRatio = container.clientWidth / container.clientHeight;
      const imgRatio = imgElement.width / imgElement.height;

      let drawWidth, drawHeight;
      if (containerRatio > imgRatio) {
        drawHeight = container.clientHeight;
        drawWidth = drawHeight * imgRatio;
      } else {
        drawWidth = container.clientWidth;
        drawHeight = drawWidth / imgRatio;
      }

      canvas.width = drawWidth;
      canvas.height = drawHeight;

      // Draw original image
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      ctx.drawImage(imgElement, 0, 0, canvas.width, canvas.height);

      const scaleX = canvas.width / imgElement.width;
      const scaleY = canvas.height / imgElement.height;

      if (image.result) {
        if (viewMode === 'rbc') {
          // Draw RBC Heatmap
          ctx.save();
          ctx.globalCompositeOperation = 'screen';
          ctx.globalAlpha = 0.4;

          image.result.rbcDensityMap.forEach((point) => {
            const x = point.x * scaleX;
            const y = point.y * scaleY;
            const radius = 150 * scaleX * point.density; // Scale radius based on density

            const gradient = ctx.createRadialGradient(x, y, 0, x, y, radius);
            // Red for high density, blue for sparse
            gradient.addColorStop(0, `rgba(239, 68, 68, ${point.density})`); // Red
            gradient.addColorStop(0.5, `rgba(234, 179, 8, ${point.density * 0.5})`); // Yellow
            gradient.addColorStop(1, 'rgba(59, 130, 246, 0)'); // Blue/Transparent

            ctx.fillStyle = gradient;
            ctx.beginPath();
            ctx.arc(x, y, radius, 0, Math.PI * 2);
            ctx.fill();
          });
          ctx.restore();
        }

        if (viewMode === 'wbc') {
          // Draw WBC Annotations
          ctx.save();
          ctx.lineWidth = 2;
          image.result.wbcBoxes.forEach((box) => {
            const x = box.x * scaleX;
            const y = box.y * scaleY;
            const w = box.w * scaleX;
            const h = box.h * scaleY;

            ctx.strokeStyle = WBC_COLORS[box.type];
            ctx.strokeRect(x, y, w, h);

            // Draw label
            ctx.fillStyle = WBC_COLORS[box.type];
            ctx.font = '10px Inter';
            const label = `${box.type} ${(box.confidence * 100).toFixed(0)}%`;
            const textWidth = ctx.measureText(label).width;
            ctx.fillRect(x, y - 14, textWidth + 4, 14);
            ctx.fillStyle = '#fff';
            ctx.fillText(label, x + 2, y - 4);
          });
          ctx.restore();
        }
      }
    };
  }, [image, viewMode]);

  if (!image) {
    return (
      <div className="flex-1 flex items-center justify-center bg-zinc-950 text-zinc-500">
        Select an image to view analysis
      </div>
    );
  }

  return (
    <div ref={containerRef} className="flex-1 bg-zinc-950 flex items-center justify-center overflow-hidden relative">
      <canvas ref={canvasRef} className="max-w-full max-h-full object-contain shadow-2xl" />
      
      {/* Overlay info */}
      <div className="absolute top-4 left-4 bg-zinc-900/80 backdrop-blur-sm p-3 rounded-lg border border-zinc-800 text-xs shadow-lg">
        <div className="text-zinc-400 mb-1 font-medium">FOV Analysis</div>
        <div className="font-mono text-zinc-200">Obj: 20x (NA=0.5)</div>
        <div className="font-mono text-zinc-200">Res: 1/2" Sensor</div>
      </div>
    </div>
  );
}
