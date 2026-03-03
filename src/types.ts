import { ImageAnalysisResult } from "./utils/mockData";

export type ImageStatus = 'pending' | 'processing' | 'completed';

export interface UploadedImage {
  id: string;
  file: File;
  previewUrl: string;
  status: ImageStatus;
  progress: number;
  result?: ImageAnalysisResult;
}

export type ViewMode = 'original' | 'wbc' | 'rbc';
