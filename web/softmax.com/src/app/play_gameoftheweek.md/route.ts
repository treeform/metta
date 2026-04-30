const GAME_OF_THE_WEEK_PROMPT_URL = "https://softmax.com/play_amongthem.md";

export function GET(_request: Request) {
  return Response.redirect(GAME_OF_THE_WEEK_PROMPT_URL, 307);
}
