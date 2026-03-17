export function getCliCallbackState(value: string | undefined): {
  callback: string | null;
  hasInvalidCallback: boolean;
} {
  if (!value) {
    return { callback: null, hasInvalidCallback: false };
  }

  let callbackUrl: URL;
  try {
    callbackUrl = new URL(value);
  } catch {
    return { callback: null, hasInvalidCallback: true };
  }

  const isAllowedHost =
    callbackUrl.hostname === "127.0.0.1" ||
    callbackUrl.hostname === "localhost" ||
    callbackUrl.hostname.endsWith(".softmax-research.net");

  return {
    callback: isAllowedHost ? callbackUrl.toString() : null,
    hasInvalidCallback: !isAllowedHost,
  };
}
