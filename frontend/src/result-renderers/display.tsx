import { useState } from "react";
import type { RendererProps } from "./registry";

export function JsonResult({data}: RendererProps) {
  return <><h4>JSON</h4><pre className="object-text">{JSON.stringify(data.data, null, 2) ?? "null"}</pre></>;
}

export function ImageResult({data}: RendererProps) {
  const [failed,setFailed] = useState(false);
  const image = data.data;
  if (!image || Array.isArray(image) || typeof image !== "object")
    return <p className="muted">No image data.</p>;
  const {mime,base64} = image;
  if ((mime !== "image/png" && mime !== "image/jpeg") || typeof base64 !== "string" ||
      base64.length > 350_000 || !/^[A-Za-z0-9+/]+={0,2}$/.test(base64))
    return <p className="error-text" role="alert">Invalid image preview.</p>;
  return failed ? <p className="error-text" role="alert">Image could not be decoded.</p> :
    <figure className="result-image"><img src={`data:${mime};base64,${base64}`}
      alt="Result image" onError={()=>setFailed(true)}/></figure>;
}
