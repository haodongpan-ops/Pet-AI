import React from 'react';
import { UploadedImage } from '../types';
import { Activity, AlertTriangle, Droplet } from 'lucide-react';

interface DashboardProps {
  images: UploadedImage[];
  selectedImage: UploadedImage | null;
}

export function Dashboard({ images, selectedImage }: DashboardProps) {
  const completedImages = images.filter(img => img.status === 'completed' && img.result);
  
  // Calculate averages
  let avgRbc = 0;
  let avgWbc = 0;
  if (completedImages.length > 0) {
    avgRbc = Math.round(completedImages.reduce((sum, img) => sum + img.result!.rbcCount, 0) / completedImages.length);
    avgWbc = Math.round(completedImages.reduce((sum, img) => sum + img.result!.wbcBoxes.length, 0) / completedImages.length);
  }

  const currentResult = selectedImage?.result;

  return (
    <div className="h-64 bg-zinc-900 border-t border-zinc-800 p-4 flex gap-4 shrink-0">
      {/* Current Image Stats */}
      <div className="flex-1 bg-zinc-950 rounded-xl border border-zinc-800 p-4 flex flex-col">
        <h3 className="text-sm font-medium text-zinc-400 mb-4 flex items-center gap-2">
          <Activity className="w-4 h-4" />
          Current FOV Data
        </h3>
        {currentResult ? (
          <div className="grid grid-cols-2 gap-4 flex-1">
            <div>
              <div className="text-3xl font-light text-zinc-100 font-mono">{currentResult.rbcCount.toLocaleString()}</div>
              <div className="text-xs text-zinc-500 uppercase tracking-wider mt-1">Est. RBC Count</div>
            </div>
            <div>
              <div className="text-3xl font-light text-zinc-100 font-mono">{currentResult.wbcBoxes.length}</div>
              <div className="text-xs text-zinc-500 uppercase tracking-wider mt-1">WBC Count</div>
            </div>
            <div className="col-span-2 mt-auto">
              <div className="flex gap-2 text-xs">
                <span className="px-2 py-1 rounded bg-purple-500/20 text-purple-400 border border-purple-500/30">
                  Neu: {currentResult.wbcCounts.Neutrophil}
                </span>
                <span className="px-2 py-1 rounded bg-blue-500/20 text-blue-400 border border-blue-500/30">
                  Lym: {currentResult.wbcCounts.Lymphocyte}
                </span>
                <span className="px-2 py-1 rounded bg-green-500/20 text-green-400 border border-green-500/30">
                  Mon: {currentResult.wbcCounts.Monocyte}
                </span>
              </div>
            </div>
          </div>
        ) : (
          <div className="flex-1 flex items-center justify-center text-zinc-600 text-sm">
            No data available
          </div>
        )}
      </div>

      {/* Group Averages */}
      <div className="flex-1 bg-zinc-950 rounded-xl border border-zinc-800 p-4 flex flex-col">
        <h3 className="text-sm font-medium text-zinc-400 mb-4 flex items-center gap-2">
          <Droplet className="w-4 h-4" />
          Batch Average ({completedImages.length} FOVs)
        </h3>
        <div className="grid grid-cols-2 gap-4 flex-1">
          <div>
            <div className="text-3xl font-light text-zinc-100 font-mono">{avgRbc.toLocaleString()}</div>
            <div className="text-xs text-zinc-500 uppercase tracking-wider mt-1">Avg RBC/FOV</div>
          </div>
          <div>
            <div className="text-3xl font-light text-zinc-100 font-mono">{avgWbc}</div>
            <div className="text-xs text-zinc-500 uppercase tracking-wider mt-1">Avg WBC/FOV</div>
          </div>
        </div>
      </div>

      {/* Pathological Alerts */}
      <div className="flex-1 bg-zinc-950 rounded-xl border border-zinc-800 p-4 flex flex-col">
        <h3 className="text-sm font-medium text-amber-500/80 mb-4 flex items-center gap-2">
          <AlertTriangle className="w-4 h-4" />
          Pathological Alerts
        </h3>
        <div className="flex-1 overflow-y-auto space-y-2">
          {currentResult?.alerts.length ? (
            currentResult.alerts.map((alert, i) => (
              <div key={i} className="text-sm text-zinc-300 bg-amber-500/10 border border-amber-500/20 p-2 rounded">
                • {alert}
              </div>
            ))
          ) : (
            <div className="text-sm text-zinc-600">No significant alerts in current FOV.</div>
          )}
        </div>
      </div>
    </div>
  );
}
