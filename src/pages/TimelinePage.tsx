import { Helmet } from 'react-helmet-async';
import { Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import Navbar from '@/components/Navbar';
import Footer from '@/components/Footer';
import ArchiveBanner from '@/components/ArchiveBanner';
import { ConflictTimeline } from '@/components/iran/charts';
import { EIA_SOURCE_ATTRIBUTION } from '@/data/oilPriceData';

const TimelinePage = () => {
  return (
    <>
      <Helmet>
        <title>The Restructuring of the Middle East — Interactive Timeline | The Fulcrum Memo</title>
        <meta
          name="description"
          content="Interactive timeline tracking the 2026 Iran conflict: strategic positioning, military operations, energy markets, and diplomacy. From Venezuela seizure through Hormuz closure."
        />
        <meta property="og:title" content="The Restructuring of the Middle East — Interactive Timeline" />
        <meta property="og:description" content="Multi-track interactive timeline showing Venezuela/tariffs/Iran sequencing with Brent price overlay." />
        <meta property="og:type" content="article" />
        <meta name="twitter:card" content="summary_large_image" />
      </Helmet>

      <div className="min-h-screen bg-background">
        <Navbar />
        <div className="pt-[64px]">
          <ArchiveBanner />
        </div>

        <main className="pt-6 pb-16">
          {/* Header */}
          <div className="container mx-auto px-4 md:px-6 mb-8">
            <motion.div
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.6 }}
              className="max-w-4xl"
            >
              <p className="text-primary text-[10px] tracking-[0.2em] uppercase mb-3">
                The Iran Trap — Asymmetric Restructuring Series
              </p>
              <h1 className="text-3xl md:text-4xl lg:text-5xl font-bold text-foreground mb-4 leading-tight">
                The Restructuring of the Middle East
              </h1>
              <p className="text-muted-foreground text-base md:text-lg leading-relaxed mb-6">
                Four tracks on one axis: strategic positioning, military operations, energy markets, and diplomacy, with the FRED Brent spot series underneath.
              </p>
              <div className="flex flex-wrap items-center gap-4 text-muted-foreground text-xs">
                <span>Series archived · data as of Apr 26, 2026</span>
              </div>

              {/* Phase 2.5: mirror tabs — Day log (/#/field-notes) · Full timeline (active). */}
              <nav
                aria-label="Field Notes sections"
                className="flex items-center gap-6 mt-8"
                style={{ borderBottom: '1px solid var(--rule)' }}
              >
                <Link
                  to="/field-notes"
                  className="pb-3 -mb-px"
                  style={{
                    fontFamily: 'var(--font-sans)',
                    fontSize: '11px',
                    fontWeight: 600,
                    letterSpacing: '0.18em',
                    textTransform: 'uppercase',
                    color: 'var(--ink-muted)',
                    borderBottom: '2px solid transparent',
                  }}
                >
                  ← Day log
                </Link>
                <span
                  aria-current="page"
                  className="pb-3 -mb-px"
                  style={{
                    fontFamily: 'var(--font-sans)',
                    fontSize: '11px',
                    fontWeight: 600,
                    letterSpacing: '0.18em',
                    textTransform: 'uppercase',
                    color: 'var(--ink)',
                    borderBottom: '2px solid var(--red)',
                  }}
                >
                  Full timeline
                </span>
              </nav>
            </motion.div>
          </div>

          {/* Full Timeline */}
          <div className="container mx-auto px-4 md:px-6">
            <ConflictTimeline mode="full" />
          </div>

          {/* Context Section */}
          <div className="container mx-auto px-4 md:px-6 mt-12">
            <motion.div
              initial={{ opacity: 0, y: 20 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true }}
              transition={{ duration: 0.6 }}
              className="max-w-4xl mx-auto"
            >
              <div className="grid md:grid-cols-2 gap-8">
                {/* How to Read */}
                <div className="bg-card border border-border rounded p-6">
                  <h3 className="text-lg font-bold text-foreground mb-4">
                    How to Read This Timeline
                  </h3>
                  <ul className="space-y-3 text-sm text-muted-foreground">
                    <li className="flex items-start gap-3">
                      <span className="w-2.5 h-2.5 rounded-full bg-[#2E7D4F] mt-1.5 shrink-0" />
                      <span>
                        <strong className="text-[#2E7D4F]">Strategic positioning</strong> (green) — Venezuela seizure, OFAC licenses, tariff escalations
                      </span>
                    </li>
                    <li className="flex items-start gap-3">
                      <span className="w-2.5 h-2.5 rounded-full bg-[#C8102E] mt-1.5 shrink-0" />
                      <span>
                        <strong className="text-[#C8102E]">Military operations</strong> (red) — Strikes, casualties, infrastructure destruction
                      </span>
                    </li>
                    <li className="flex items-start gap-3">
                      <span className="w-2.5 h-2.5 rounded-full bg-[#B07D2B] mt-1.5 shrink-0" />
                      <span>
                        <strong className="text-[#B07D2B]">Energy & markets</strong> (amber) — Oil prices, Hormuz closure, infrastructure hits
                      </span>
                    </li>
                    <li className="flex items-start gap-3">
                      <span className="w-2.5 h-2.5 rounded-full bg-[#1F3A5F] mt-1.5 shrink-0" />
                      <span>
                        <strong className="text-[#1F3A5F]">Diplomacy</strong> (blue) — Negotiations, ultimatums, mediation attempts
                      </span>
                    </li>
                  </ul>
                </div>

                {/* The Pattern */}
                <div className="bg-card border border-border rounded p-6">
                  <h3 className="text-lg font-bold text-foreground mb-4">
                    The Pattern
                  </h3>
                  <p className="text-sm text-muted-foreground leading-relaxed mb-4">
                    Green events cluster in January (asset acquisition). Amber spans January-February
                    (leverage positioning). Red starts Feb 28 (detonation). The price line is flat
                    during pre-positioning, then explodes at the exact moment all pieces are in place.
                  </p>
                  <p className="text-sm text-muted-foreground leading-relaxed">
                    Toggle tracks on/off to see how the narrative changes when you hide different
                    dimensions of the conflict.
                  </p>
                </div>
              </div>

              {/* Source Attribution */}
              <div className="mt-8 pt-6 border-t border-border text-center">
                <p className="text-[10px] text-muted-foreground">
                  {EIA_SOURCE_ATTRIBUTION} (FRED DCOILBRENTEU). Event data compiled from The Fulcrum Memo field notes.
                </p>
                <p className="text-[10px] text-muted-foreground mt-1">
                  Series archived. Data frozen at Apr 26, 2026.
                </p>
              </div>
            </motion.div>
          </div>
        </main>

        <Footer />
      </div>
    </>
  );
};

export default TimelinePage;
