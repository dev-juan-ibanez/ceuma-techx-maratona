import { Suspense } from "react";

import EditorQuestao from "@/components/professor/EditorQuestao";
import { Carregando } from "@/components/ui";

export default function Page() {
  return (
    <Suspense fallback={<Carregando />}>
      <EditorQuestao />
    </Suspense>
  );
}
