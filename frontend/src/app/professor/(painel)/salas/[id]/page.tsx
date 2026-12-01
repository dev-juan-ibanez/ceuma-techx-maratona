import { Suspense } from "react";

import SalaPainel from "@/components/professor/SalaPainel";
import { Carregando } from "@/components/ui";

// O id só é conhecido na requisição: com Cache Components, useParams precisa de um Suspense.
export default function Page() {
  return (
    <Suspense fallback={<Carregando />}>
      <SalaPainel />
    </Suspense>
  );
}
