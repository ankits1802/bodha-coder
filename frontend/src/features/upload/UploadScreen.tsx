"use client";

import { useState } from "react";
import { AreaGuard } from "@/components/shared/AreaGuard";
import { PageHeader } from "@/components/ui/PageHeader";
import { RemoteView } from "@/components/ui/RemoteView";
import { useRemote } from "@/hooks/useRemote";
import { useUsageTask } from "@/hooks/useUsageTask";
import { RecentUploads } from "./components/RecentUploads";
import { UploadWorkspace } from "./components/UploadWorkspace";
import { UPLOAD_TEXT } from "./strings";
import { loadReferences } from "./uploadReferences";
import { useNoProviders } from "./useNoProviders";

function UploadContent() {
  const references = useRemote("upload:references", loadReferences);
  const [uploads, setUploads] = useState(0);
  const usage = useUsageTask("upload");
  const noProviders = useNoProviders();
  const text = { loading: UPLOAD_TEXT.loading, empty: noProviders.empty, retry: UPLOAD_TEXT.retry };
  return (
    <>
      <RemoteView
        state={references.state}
        text={text}
        isEmpty={(data) => data.providers.length === 0}
        emptyAction={noProviders.action}
        onRetry={references.reload}
      >
        {(data) => (
          <UploadWorkspace
            references={data}
            maxFileMb={data.maxFileMb}
            picker={data.picker}
            onUploaded={() => {
              usage.complete();
              setUploads((count) => count + 1);
            }}
          />
        )}
      </RemoteView>
      <RecentUploads refresh={uploads} />
    </>
  );
}

export function UploadScreen() {
  return (
    <>
      <PageHeader title={UPLOAD_TEXT.title} />
      <AreaGuard area="upload">
        <UploadContent />
      </AreaGuard>
    </>
  );
}
