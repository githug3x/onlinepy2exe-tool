import worker from "../../worker/src/index.js";

export async function onRequest(context) {
  const ctx = { waitUntil: (promise) => context.waitUntil(promise) };
  return worker.fetch(context.request, context.env, ctx);
}
