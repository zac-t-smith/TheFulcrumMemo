import { Toaster } from "@/components/ui/toaster";
import { Toaster as Sonner } from "@/components/ui/sonner";
import { TooltipProvider } from "@/components/ui/tooltip";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { HashRouter, Routes, Route, Navigate } from "react-router-dom";
import { HelmetProvider } from "react-helmet-async";
import { ScrollToTop } from "@/components/ScrollToTop";
import Index from "./pages/Index";
import NotFound from "./pages/NotFound";
import MemosPage from "./pages/Memos";
import Resume from "./pages/Resume";
import KirklandsMemo from "./pages/memos/KirklandsMemo";
import LycraMemo from "./pages/memos/LycraMemo";
import PartyCityMemo from "./pages/memos/PartyCityMemo";
import IranMemoPartIFull from "./pages/memos/IranMemoPartIFull";
import IranMemoPartIIFull from "./pages/memos/IranMemoPartIIFull";
import IranMemoPartIIIFull from "./pages/memos/IranMemoPartIIIFull";
import ShadowPartnerMemo from "./pages/memos/ShadowPartnerMemo";
import RebuildMemo from "./pages/memos/RebuildMemo";
import FieldNotesIndex from "./pages/field-notes/FieldNotesIndex";
import TrackersIndex from "./pages/trackers/TrackersIndex";
import DataCenterTracker from "./pages/trackers/DataCenterTracker";
import RadarToday from "./pages/trackers/radar/RadarToday";
import RadarExplore from "./pages/trackers/radar/RadarExplore";
import RadarCompany from "./pages/trackers/radar/RadarCompany";
import RadarMethod from "./pages/trackers/radar/RadarMethod";
import CreditCycleGauge from "./pages/trackers/CreditCycleGauge";
import HormuzTracker from "./pages/trackers/HormuzTracker";
import CubaMigrationTracker from "./pages/trackers/CubaMigrationTracker";
import FieldNoteDay from "./pages/field-notes/FieldNoteDay";
import ClosingDispatch from "./pages/field-notes/ClosingDispatch";
import Scorecard from "./pages/Scorecard";
import TimelinePage from "./pages/TimelinePage";
import PositionsPage from "./pages/Positions";
import FulcrumIndexPage from "./pages/FulcrumIndex";
import About from "./pages/About";
import Contact from "./pages/Contact";
import RestorationCaseStudy from "./pages/casework/RestorationCaseStudy";
import PrintMemoShell from "./pages/print/PrintMemoShell";

const queryClient = new QueryClient();

const App = () => (
  <HelmetProvider>
    <QueryClientProvider client={queryClient}>
      <TooltipProvider>
        <Toaster />
        <Sonner />
        <HashRouter>
          <ScrollToTop />
          <Routes>
            <Route path="/" element={<Index />} />
            <Route path="/resume" element={<Resume />} />
            <Route path="/memos" element={<MemosPage />} />
            {/* Phase 1 aliases — old URLs keep working */}
            <Route path="/research" element={<MemosPage />} />
            <Route path="/track-record" element={<PositionsPage />} />
            <Route path="/memos/kirklands" element={<KirklandsMemo />} />
            <Route path="/memos/lycra" element={<LycraMemo />} />
            <Route path="/memos/party-city" element={<PartyCityMemo />} />
            <Route path="/memos/iran" element={<IranMemoPartIFull />} />
            <Route path="/memos/iran-part-ii" element={<IranMemoPartIIFull />} />
            <Route path="/memos/iran-part-iii" element={<IranMemoPartIIIFull />} />
            <Route path="/memos/shadow-partner" element={<ShadowPartnerMemo />} />
            <Route path="/memos/rebuild" element={<RebuildMemo />} />
            <Route path="/field-notes" element={<FieldNotesIndex />} />
            <Route path="/field-notes/closing-dispatch" element={<ClosingDispatch />} />
            <Route path="/field-notes/:day" element={<FieldNoteDay />} />
            <Route path="/scorecard" element={<Scorecard />} />
            <Route path="/positions" element={<PositionsPage />} />
            <Route path="/timeline" element={<TimelinePage />} />
            <Route path="/fulcrum-index" element={<FulcrumIndexPage />} />
            <Route path="/trackers" element={<TrackersIndex />} />
            <Route path="/trackers/data-centers" element={<DataCenterTracker />} />
            <Route path="/trackers/distress-radar" element={<RadarToday />} />
            <Route path="/trackers/distress-radar/explore" element={<RadarExplore />} />
            <Route path="/trackers/distress-radar/company/:cik" element={<RadarCompany />} />
            <Route path="/trackers/distress-radar/method" element={<RadarMethod />} />
            <Route path="/trackers/credit-cycle" element={<CreditCycleGauge />} />
            <Route path="/trackers/hormuz" element={<HormuzTracker />} />
            <Route path="/trackers/cuba-migration" element={<CubaMigrationTracker />} />
            <Route path="/about" element={<About />} />
            <Route path="/contact" element={<Contact />} />
            <Route path="/casework" element={<Navigate to="/casework/restoration" replace />} />
            <Route path="/casework/restoration" element={<RestorationCaseStudy />} />
            <Route path="/print/memos/:slug" element={<PrintMemoShell />} />
            {/* ADD ALL CUSTOM ROUTES ABOVE THE CATCH-ALL "*" ROUTE */}
            <Route path="*" element={<NotFound />} />
          </Routes>
        </HashRouter>
      </TooltipProvider>
    </QueryClientProvider>
  </HelmetProvider>
);

export default App;
