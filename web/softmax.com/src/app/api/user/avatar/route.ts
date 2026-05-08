import { randomUUID } from "crypto";

import {
  DeleteObjectCommand,
  PutObjectCommand,
  S3Client,
} from "@aws-sdk/client-s3";
import { NextResponse } from "next/server";
import sharp from "sharp";

import { auth } from "@/lib/auth";
import { prisma } from "@/lib/db/prisma";

const AVATAR_BUCKET = "softmax-public";
const AVATAR_PREFIX = "avatars/users";
const MAX_UPLOAD_SIZE = 5 * 1024 * 1024;
const ALLOWED_TYPES = new Set([
  "image/jpeg",
  "image/png",
  "image/webp",
  "image/gif",
]);
const SIZES = { full: 256, thumb: 64 } as const;

const s3 = new S3Client({ region: "us-east-1" });

function avatarUrl(userId: string, size: string, bust: string): string {
  return `https://${AVATAR_BUCKET}.s3.us-east-1.amazonaws.com/${AVATAR_PREFIX}/${userId}/${size}.webp?v=${bust}`;
}

export async function POST(request: Request) {
  const session = await auth();
  if (!session?.user?.id) {
    return NextResponse.json({ error: "Not authenticated" }, { status: 401 });
  }

  const formData = await request.formData();
  const file = formData.get("file");
  if (!(file instanceof File)) {
    return NextResponse.json({ error: "No file provided" }, { status: 400 });
  }

  if (!ALLOWED_TYPES.has(file.type)) {
    return NextResponse.json(
      { error: `File type ${file.type} not allowed` },
      { status: 400 },
    );
  }

  if (file.size > MAX_UPLOAD_SIZE) {
    return NextResponse.json(
      { error: "File too large (max 5MB)" },
      { status: 400 },
    );
  }

  const buffer = Buffer.from(await file.arrayBuffer());

  const userId = session.user.id;
  const bust = randomUUID().slice(0, 8);

  for (const [sizeName, px] of Object.entries(SIZES)) {
    const resized = await sharp(buffer)
      .resize(px, px, { fit: "cover", position: "centre" })
      .webp({ quality: 85 })
      .toBuffer();

    await s3.send(
      new PutObjectCommand({
        Bucket: AVATAR_BUCKET,
        Key: `${AVATAR_PREFIX}/${userId}/${sizeName}.webp`,
        Body: resized,
        ContentType: "image/webp",
        CacheControl: "public, max-age=31536000, immutable",
      }),
    );
  }

  const imageUrl = avatarUrl(userId, "full", bust);

  await prisma.user.update({
    where: { id: userId },
    data: { image: imageUrl },
  });

  return NextResponse.json({ image: imageUrl });
}

export async function DELETE() {
  const session = await auth();
  if (!session?.user?.id) {
    return NextResponse.json({ error: "Not authenticated" }, { status: 401 });
  }

  const userId = session.user.id;

  for (const sizeName of Object.keys(SIZES)) {
    await s3.send(
      new DeleteObjectCommand({
        Bucket: AVATAR_BUCKET,
        Key: `${AVATAR_PREFIX}/${userId}/${sizeName}.webp`,
      }),
    );
  }

  await prisma.user.update({
    where: { id: userId },
    data: { image: null },
  });

  return NextResponse.json({ image: null });
}
