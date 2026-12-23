import {put, get, list, del} from '@vercel/blob';
export {list, del};
export async function read(path) {
  const blob = await get(path, {access:'private',useCache:false});
  return blob ? new Response(blob.stream).json() : null;
}
export function write(path, object, replace = false, ttlDays = 1) {
  return put(path, JSON.stringify(object), {access:'private', addRandomSuffix:false,
    allowOverwrite:replace, contentType:'application/json', cacheControlMaxAge:0, ttlDays});
}
