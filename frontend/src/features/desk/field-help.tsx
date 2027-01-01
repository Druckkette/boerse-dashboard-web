"use client";

import { Explanation } from "@/components/ui/explanation";

export function FieldHelp({ label, text }: { label: string; text: string }) {
  return <Explanation label={label} text={text} iconOnly />;
}
