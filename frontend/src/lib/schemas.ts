import { z } from "zod";

export const loginSchema = z.object({
  email: z.string().email("Enter a valid email address."),
  password: z.string().min(1, "Password is required."),
});

export const registerSchema = z.object({
  full_name: z.string().min(2, "Full name must be at least 2 characters."),
  email: z.string().email("Enter a valid email address."),
  password: z.string().min(8, "Password must be at least 8 characters."),
  workspace_name: z.string().max(120).optional(),
});

export const newAnalysisSchema = z.object({
  title: z.string().max(255).optional(),
  keywordsText: z.string().min(2, "Enter at least one keyword or topic."),
  domain_preset: z.enum([
    "product_intelligence",
    "political_scheme",
    "brand_reputation",
    "general",
  ]),
  target_languages: z.array(z.string()).min(1, "Select at least one language."),
  max_videos: z.coerce.number().int().min(10, "Minimum 10 videos").max(50, "Maximum 50 videos"),
  token_budget: z.coerce.number().int().min(10000).max(5000000),
  use_batch_api: z.boolean().default(false),
});

export const modelRegistrySchema = z.object({
  fast_model: z.string().min(2, "Fast model ID is required."),
  reasoning_model: z.string().min(2, "Reasoning model ID is required."),
  transcription_model: z.string().min(2, "Transcription model ID is required."),
});

export const chatQuestionSchema = z.object({
  question: z.string().min(2, "Ask a question of at least 2 characters.").max(2000),
});

export type LoginFormValues = z.infer<typeof loginSchema>;
export type RegisterFormValues = z.infer<typeof registerSchema>;
export type NewAnalysisFormValues = z.infer<typeof newAnalysisSchema>;
export type ModelRegistryFormValues = z.infer<typeof modelRegistrySchema>;
export type ChatQuestionFormValues = z.infer<typeof chatQuestionSchema>;
