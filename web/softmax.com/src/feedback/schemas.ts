import { z } from "zod";

export const feedbackSessionNameSchema = z.string().trim().min(1).max(120);
export const feedbackRouteSchema = z.string().trim().min(1).max(4000);

const feedbackSelectorSchema = z.string().trim().min(1).max(4000);
const feedbackTargetTextSchema = z.string().trim().max(2000).optional();
const feedbackBodySchema = z.string().trim().min(1).max(8000);
const feedbackTextSchema = z.string().max(8000);
const feedbackQuoteContextSchema = z.string().max(200);
const feedbackCoordinateSchema = z.number().int().min(-100000).max(1000000);

export const feedbackSessionCreateSchema = z.object({
  name: feedbackSessionNameSchema.optional(),
});

export const feedbackSessionUpdateSchema = z
  .object({
    name: feedbackSessionNameSchema.optional(),
    lastActiveRoute: feedbackRouteSchema.optional(),
    archived: z.boolean().optional(),
  })
  .refine(
    (input) =>
      input.name !== undefined ||
      input.lastActiveRoute !== undefined ||
      input.archived !== undefined,
    { message: "Expected a session update" },
  );

export const feedbackPageQuerySchema = z.object({
  pageRoute: feedbackRouteSchema,
});

const feedbackTargetSchema = z.object({
  sessionId: z.string().trim().min(1),
  pageRoute: feedbackRouteSchema,
  pageUrl: z.string().url().max(4000),
  selector: feedbackSelectorSchema,
  targetText: feedbackTargetTextSchema,
  rectX: feedbackCoordinateSchema,
  rectY: feedbackCoordinateSchema,
  rectWidth: feedbackCoordinateSchema,
  rectHeight: feedbackCoordinateSchema,
  viewportWidth: feedbackCoordinateSchema,
  viewportHeight: feedbackCoordinateSchema,
});

export const feedbackCommentCreateSchema = feedbackTargetSchema.extend({
  body: feedbackBodySchema,
});

export const feedbackCommentUpdateSchema = z.object({
  body: feedbackBodySchema,
});

export const feedbackTextEditCreateSchema = feedbackTargetSchema.extend({
  beforeText: feedbackTextSchema,
  afterText: feedbackTextSchema,
});

export const feedbackTextEditUpdateSchema = feedbackTargetSchema
  .omit({ sessionId: true })
  .extend({
    afterText: feedbackTextSchema,
  });

export const feedbackTextCommentCreateSchema = z.object({
  sessionId: z.string().trim().min(1),
  pageRoute: feedbackRouteSchema,
  pageUrl: z.string().url().max(4000),
  anchorSelector: feedbackSelectorSchema,
  selectedText: feedbackTextSchema.min(1),
  quotePrefix: feedbackQuoteContextSchema,
  quoteSuffix: feedbackQuoteContextSchema,
  startOffset: feedbackCoordinateSchema,
  endOffset: feedbackCoordinateSchema,
  rectX: feedbackCoordinateSchema,
  rectY: feedbackCoordinateSchema,
  rectWidth: feedbackCoordinateSchema,
  rectHeight: feedbackCoordinateSchema,
  viewportWidth: feedbackCoordinateSchema,
  viewportHeight: feedbackCoordinateSchema,
  body: feedbackBodySchema,
});

export const feedbackTextCommentUpdateSchema = z.object({
  body: feedbackBodySchema,
});
