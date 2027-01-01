import { connection } from "next/server";
import { isBetaMode } from "@/lib/beta/policy";
import { ReportExportButton } from "@/features/stocks/report-export-button";
import { StockDetailTabs } from "@/features/stocks/stock-detail-tabs";

export default async function StockDetailPage({ params }: { params: Promise<{ ticker: string }> }) {
  await connection();
  const { ticker } = await params;
  const clean = ticker.toUpperCase();
  return <StockDetailTabs ticker={clean} reportAction={isBetaMode() ? null : <ReportExportButton ticker={clean} />} />;
}
