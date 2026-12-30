import { api } from "../../api";
import { LoadState, SectionHeader } from "../../components/Common";
import { useLoader } from "../../hooks";
import { ToolExecTable } from "./ConversationDetail";

export default function ToolExecutions() {
  const { data, error, loading, reload } = useLoader(() => api.toolExecutions(100));
  return (
    <div>
      <SectionHeader
        title="Eksekusi tool"
        subtitle="100 eksekusi tool terakhir. Input sudah disamarkan (redacted)."
        actions={
          <button className="btn btn-outline btn-sm" onClick={() => void reload()}>
            ↻ Muat ulang
          </button>
        }
      />
      <LoadState loading={loading && !data} error={error} />
      {data && (
        <div className="card">
          <ToolExecTable rows={data} showConversation />
        </div>
      )}
    </div>
  );
}
