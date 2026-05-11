import alchemy, { secret } from "alchemy";
import { LogPushJob, R2Bucket } from "alchemy/cloudflare";

const bucketName = process.env.LOGS_BUCKET_NAME;
const r2AccessKeyId = process.env.R2_ACCESS_KEY_ID;
const r2SecretAccessKey = process.env.R2_SECRET_ACCESS_KEY;
const cfAccountId = process.env.CLOUDFLARE_ACCOUNT_ID;
if (!bucketName || !r2AccessKeyId || !r2SecretAccessKey || !cfAccountId) {
  throw new Error(
    "LOGS_BUCKET_NAME, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY, and CLOUDFLARE_ACCOUNT_ID must be set",
  );
}

const app = await alchemy("antfarm-logs");

const bucket = await R2Bucket("logs", {
  name: bucketName,
});

const destination = secret(
  `r2://${bucket.name}/{DATE}?account-id=${cfAccountId}&access-key-id=${r2AccessKeyId}&secret-access-key=${r2SecretAccessKey}`,
);

await LogPushJob("workers-logs", {
  dataset: "workers_trace_events",
  destination,
  enabled: true,
  maxUploadIntervalSeconds: 30,
});

console.log(`Logs bucket: ${bucket.name}`);

await app.finalize();
