/** Keep the original browser preferences on the personal dashboard. */
export function storageKey(key:string){
  const id=typeof document==="undefined"?undefined:document.documentElement.dataset.member;
  return id ? "member:"+id+":"+key : key;
}
