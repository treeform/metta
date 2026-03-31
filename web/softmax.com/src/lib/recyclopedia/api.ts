import { NextResponse } from "next/server";
import { z } from "zod";

const optionalAnalyticsStringSchema = z
  .string()
  .trim()
  .min(1)
  .max(400)
  .nullable()
  .optional();

const recyclopediaAnalyticsSchema = z
  .object({
    distinctId: optionalAnalyticsStringSchema,
    sessionId: optionalAnalyticsStringSchema,
    traceId: optionalAnalyticsStringSchema,
    pagePath: optionalAnalyticsStringSchema,
  })
  .optional();

const recyclopediaChatMessageSchema = z.object({
  role: z.enum(["user", "assistant"]),
  content: z.string().trim().min(1).max(12000),
});

async function parseRecyclopediaRouteRequest<T>(
  request: Request,
  schema: z.ZodType<T>,
) {
  let body: unknown;

  try {
    body = await request.json();
  } catch {
    return {
      success: false as const,
      response: NextResponse.json(
        { error: "Invalid JSON body" },
        { status: 400 },
      ),
    };
  }

  const parsed = schema.safeParse(body);
  if (!parsed.success) {
    return {
      success: false as const,
      response: NextResponse.json(
        {
          error: "Invalid input",
          details: parsed.error.flatten(),
        },
        { status: 400 },
      ),
    };
  }

  return {
    success: true as const,
    data: parsed.data,
  };
}

export {
  parseRecyclopediaRouteRequest,
  recyclopediaAnalyticsSchema,
  recyclopediaChatMessageSchema,
};
