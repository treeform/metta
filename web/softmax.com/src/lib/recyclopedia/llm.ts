import "server-only";

import {
  BedrockRuntimeClient,
  ConverseCommand,
  type ContentBlock,
} from "@aws-sdk/client-bedrock-runtime";

const DEFAULT_BEDROCK_REGION =
  process.env.AWS_REGION ?? process.env.AWS_DEFAULT_REGION ?? "us-east-1";
export const BEDROCK_MODEL_IDS = {
  haiku:
    "arn:aws:bedrock:us-east-1:751442549699:application-inference-profile/ofev5tg1f9fn",
  sonnet:
    "arn:aws:bedrock:us-east-1:751442549699:application-inference-profile/h1r0063qq5lr",
  opus: "arn:aws:bedrock:us-east-1:751442549699:application-inference-profile/2dudlje08q7f",
} as const;

const runtimeClient = new BedrockRuntimeClient({
  region: DEFAULT_BEDROCK_REGION,
});

function getSystemPrompt(): string {
  return [
    "You answer questions about Softmax Recyclopedia notes.",
    "Use only the provided note content.",
    "If the answer is not in the note, say so plainly.",
    "Be concise and quote short phrases only when necessary.",
  ].join("\n");
}

export async function askBedrock({
  systemPrompt,
  userPrompt,
  maxTokens = 700,
  temperature = 0.2,
  modelId,
  additionalModelRequestFields,
}: {
  systemPrompt: string;
  userPrompt: string;
  maxTokens?: number;
  temperature?: number;
  modelId: string;
  additionalModelRequestFields?: Record<string, unknown>;
}): Promise<string> {
  const commandInput = {
    modelId,
    system: [{ text: systemPrompt }],
    messages: [
      {
        role: "user" as const,
        content: [{ text: userPrompt }],
      },
    ],
    inferenceConfig: {
      maxTokens,
      temperature,
    },
    ...(additionalModelRequestFields ? { additionalModelRequestFields } : {}),
  };

  const response = await runtimeClient.send(
    new ConverseCommand(commandInput as any),
  );

  const text = response.output?.message?.content
    ?.filter((part: ContentBlock) => "text" in part)
    .map((part) => part.text)
    .join("")
    .trim();

  if (!text) {
    throw new Error("Bedrock returned no text output");
  }

  return text;
}

export async function answerRecyclopediaQuestion({
  title,
  source,
  question,
  modelId,
}: {
  title: string;
  source: string;
  question: string;
  modelId: string;
}): Promise<string> {
  return await askBedrock({
    systemPrompt: getSystemPrompt(),
    userPrompt: [
      `Note title: ${title}`,
      "",
      "Note source:",
      source,
      "",
      `Question: ${question}`,
    ].join("\n"),
    modelId,
  });
}
