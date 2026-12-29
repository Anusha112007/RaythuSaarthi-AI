import React from 'react';
import { Link } from 'react-router-dom';
import { BadgeCheck, Layers, Mic, PhoneCall } from 'lucide-react';
import { PublicNavbar } from '../components/PublicNavbar';
import { RythuBotCharacter } from '../components/RythuBot';
import { AgriculturalIllustration, AgriculturalIllustrationName } from '../components/AgriculturalIllustration';
import { BrandLogo, Button } from '../components/UI';
import { useApp } from '../contexts/AppContext';

export const LandingPage: React.FC = () => {
  const { lang } = useApp();
  const isTe = lang === 'te';

  const cropCards: Array<{ name: AgriculturalIllustrationName; title: string; te: string }> = [
    { name: 'red_chilli', title: 'Red Chilli', te: 'ఎండు మిర్చి' },
    { name: 'paddy_field', title: 'Paddy', te: 'వరి' },
    { name: 'cotton', title: 'Cotton', te: 'పత్తి' },
    { name: 'maize', title: 'Maize', te: 'మొక్కజొన్న' },
    { name: 'tomato', title: 'Tomato', te: 'టమాటా' },
    { name: 'mango', title: 'Mango', te: 'మామిడి' },
  ];

  const steps = isTe
    ? [
        { art: 'farmer_field' as const, bg: 'bg-[#E8F2DC]', border: 'border-[#76B947]', title: '1. రైతుసారథితో మాట్లాడండి', desc: 'మీ పంట, పరిమాణం మరియు ఆశించే ధరను తెలుగు లేదా ఇంగ్లీష్‌లో చెప్పండి.' },
        { art: 'buyer_trader' as const, bg: 'bg-[#E6F6FC]', border: 'border-[#69C9E8]', title: '2. ధృవీకరించబడిన కొనుగోలుదారులు', desc: 'మీ పంటకు సరిపోయే నిజమైన నమోదిత కొనుగోలుదారులను స్వయంగా కనుగొంటుంది.' },
        { art: 'weighing_scale' as const, bg: 'bg-[#FFF6DC]', border: 'border-[#F4C95D]', title: '3. నికర ఆదాయం పోలిక', desc: 'రవాణా ఖర్చులు తీసివేసిన తర్వాత అసలు నికర ధరను ఖచ్చితంగా చూపిస్తుంది.' },
        { art: 'fpo_group' as const, bg: 'bg-[#FDEEE5]', border: 'border-[#E88B59]', title: '4. FPO ఉమ్మడి విక్రయం', desc: 'రైతులంతా కలిసి FPO ద్వారా పెద్ద మొత్తంలో అమ్మి మంచి ధర పొందవచ్చు.' },
        { art: 'verified_document' as const, bg: 'bg-[#E8F2DC]', border: 'border-[#367C39]', title: '5. విశ్వసనీయ ధృవీకరణ', desc: 'FPO అధికారులు రైతులను, అడ్మిన్లు బయ్యర్ GST వివరాలను ధృవీకరిస్తారు.' },
        { art: 'negotiation' as const, bg: 'bg-[#E6F6FC]', border: 'border-[#3FA3C6]', title: '6. 3-వే AI కాల్ & ఒప్పందం', desc: 'రైతు, కొనుగోలుదారు మరియు రైతుసారథి కలిసి రికార్డెడ్ ఆడియో రుజువుతో ఖరారు చేస్తారు.' },
      ]
    : [
        { art: 'farmer_field' as const, bg: 'bg-[#E8F2DC]', border: 'border-[#76B947]', title: '1. Talk to RythuSaarathi', desc: 'Speak your crop, quantity, and expected price naturally in Telugu or English.' },
        { art: 'buyer_trader' as const, bg: 'bg-[#E6F6FC]', border: 'border-[#69C9E8]', title: '2. Match Verified Buyers', desc: 'Dynamically discovers only real, verified registered buyers for your crop.' },
        { art: 'weighing_scale' as const, bg: 'bg-[#FFF6DC]', border: 'border-[#F4C95D]', title: '3. Compare Net Earnings', desc: 'Deterministic Python math shows exact net payouts after transport costs.' },
        { art: 'fpo_group' as const, bg: 'bg-[#FDEEE5]', border: 'border-[#E88B59]', title: '4. Collective FPO Selling', desc: 'Farmers pool authorised harvests through FPOs for bulk bargaining power.' },
        { art: 'verified_document' as const, bg: 'bg-[#E8F2DC]', border: 'border-[#367C39]', title: '5. Verified Trust', desc: 'FPO officers verify farmers; admins verify commercial buyer GST details.' },
        { art: 'negotiation' as const, bg: 'bg-[#E6F6FC]', border: 'border-[#3FA3C6]', title: '6. 3-Way AI Call & Deal', desc: 'Seller, buyer and RythuSaarathi mediate terms with replayable audio proof.' },
      ];

  const helpers = isTe
    ? [
        { variant: 'farmer' as const, title: 'రైతు సహాయకుడు', desc: 'తెలుగులో పంట వివరాలు చెప్పి కొనుగోలుదారుల ఆఫర్లను పోల్చుకోండి.', to: '/voice', btn: 'primary' as const, btnText: 'తెరవండి' },
        { variant: 'buyer' as const, title: 'కొనుగోలుదారు సహాయకుడు', desc: 'మీ అవసరమైన పంట & పరిమాణాన్ని అప్‌డేట్ చేసి ప్రతిపాదనలు చూడండి.', to: '/voice?role=buyer', btn: 'blue' as const, btnText: 'తెరవండి' },
        { variant: 'fpo' as const, title: 'FPO సహాయకుడు', desc: 'ఉమ్మడి పంట నిల్వలు, బల్క్ మ్యాచింగ్ మరియు రైతుల చెల్లింపుల నిర్వహణ.', to: '/voice?role=fpo', btn: 'purple' as const, btnText: 'తెరవండి' },
      ]
    : [
        { variant: 'farmer' as const, title: 'Farmer RythuSaarathi', desc: 'Lists crops by voice, checks real offers, and negotiates in Telugu.', to: '/voice', btn: 'primary' as const, btnText: 'Open Farmer RythuSaarathi' },
        { variant: 'buyer' as const, title: 'Buyer RythuSaarathi', desc: 'Updates procurement capacity & reviews Farmer and FPO proposals.', to: '/voice?role=buyer', btn: 'blue' as const, btnText: 'Open Buyer RythuSaarathi' },
        { variant: 'fpo' as const, title: 'FPO RythuSaarathi', desc: 'Manages collective inventory, bulk buyer matching & member payouts.', to: '/voice?role=fpo', btn: 'purple' as const, btnText: 'Open FPO RythuSaarathi' },
      ];

  return (
    <div className={`min-h-screen bg-[#FFF9EC] text-[#283B2A] ${isTe ? 'telugu-text' : ''}`}>
      <PublicNavbar />

      {/* HERO — Original Agricultural AI Robot & Indian Marketplace Scene */}
      <section className="mx-auto grid max-w-6xl items-center gap-10 px-4 py-12 sm:px-6 md:py-16 lg:grid-cols-12">
        <div className="flex flex-col items-center justify-center lg:col-span-6">
          <div className="relative flex flex-col items-center">
            <div className="mb-3 rounded-2xl border-2 border-[#D4E3C3] bg-white px-5 py-2.5 text-center shadow-tactile">
              <p className="text-sm font-extrabold text-[#283B2A] telugu-text">
                {isTe
                  ? 'నమస్కారం రైతన్న! నేను మీ రైతుసారథిని 👋'
                  : 'Namaskaram! I’m RythuSaarathi — your AI crop broker.'}
              </p>
            </div>
            <div className="relative flex items-end justify-center">
              <AgriculturalIllustration
                name="hero_marketplace"
                className="hidden h-44 w-56 opacity-95 sm:block -mr-10 mb-3"
                label="Indian agricultural marketplace with warehouse, produce basket and transport truck"
              />
              <RythuBotCharacter state="greeting" variant="farmer" size="xl" />
            </div>
            <div className="mt-4 flex flex-wrap justify-center gap-2">
              <span className="rounded-full border-2 border-[#76B947] bg-[#E8F2DC] px-3 py-1 text-xs font-extrabold text-[#367C39]">
                {isTe ? 'రైతులు' : 'Farmers'}
              </span>
              <span className="rounded-full border-2 border-[#E88B59] bg-[#FDEEE5] px-3 py-1 text-xs font-extrabold text-[#C46838]">
                {isTe ? 'FPO సంఘాలు' : 'FPO Collectives'}
              </span>
              <span className="rounded-full border-2 border-[#69C9E8] bg-[#E6F6FC] px-3 py-1 text-xs font-extrabold text-[#2881A1]">
                {isTe ? 'ధృవీకరించబడిన బయ్యర్లు' : 'Verified Buyers'}
              </span>
            </div>
          </div>
        </div>

        <div className="text-center lg:col-span-6 lg:text-left">
          <span className="inline-flex items-center gap-1.5 rounded-full border-2 border-[#F4C95D] bg-[#FFF6DC] px-3 py-1 text-xs font-extrabold text-[#8A6510]">
            {isTe ? 'మీ పంట. మీ ధర. మీ నిర్ణయం.' : 'Your crop. Your price. Your choice.'}
          </span>
          <h1 className="mt-4 font-display text-3xl font-bold leading-[1.2] text-[#283B2A] sm:text-5xl">
            {isTe ? (
              <span className="telugu-text">మంచి ధర ఒక సంభాషణతోనే మొదలవుతుంది.</span>
            ) : (
              'Better prices begin with a conversation.'
            )}
          </h1>
          <p className="mx-auto mt-4 max-w-md text-base font-semibold leading-relaxed text-[#5F705D] lg:mx-0">
            {isTe
              ? 'రైతుసారథి AI తో మాట్లాడండి, ధృవీకరించబడిన కొనుగోలుదారులను కనుగొనండి మరియు మీ పంటను నమ్మకంగా అమ్మండి.'
              : 'Speak to RythuSaarathi, discover verified agricultural buyers, and negotiate fair deals in Telugu or English.'}
          </p>

          <div className="mx-auto mt-8 flex max-w-sm flex-col gap-3 lg:mx-0">
            <Link to="/register">
              <Button size="lg" className="w-full text-base tracking-wider">
                {isTe ? 'ఇప్పుడే ప్రారంభించండి' : 'GET STARTED'}
              </Button>
            </Link>
            <Link to="/login">
              <Button size="lg" variant="outline" className="w-full text-sm tracking-wider text-[#367C39]">
                {isTe ? 'నాకు ఇప్పటికే ఖాతా ఉంది' : 'I ALREADY HAVE AN ACCOUNT'}
              </Button>
            </Link>
            <Link
              to="/voice"
              className="mt-1 inline-flex items-center justify-center gap-1.5 text-sm font-extrabold text-[#367C39] hover:text-[#E88B59] lg:justify-start"
            >
              <Mic className="h-4 w-4" />
              {isTe ? 'రైతుసారథి వాయిస్ ఏజెంట్‌తో మాట్లాడండి →' : 'Talk to RythuSaarathi Voice Agent →'}
            </Link>
          </div>
        </div>
      </section>

      {/* TRUST STRIP */}
      <div className="border-y-2 border-[#D4E3C3] bg-white py-4">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-center gap-6 px-4 text-xs font-extrabold text-[#5F705D] sm:gap-10">
          <span className="inline-flex items-center gap-1.5"><Mic className="h-4 w-4 text-[#76B947]" /> {isTe ? 'తెలుగు & ఇంగ్లీష్ వాయిస్' : 'Telugu & English Voice'}</span>
          <span className="inline-flex items-center gap-1.5"><BadgeCheck className="h-4 w-4 text-[#3FA3C6]" /> {isTe ? 'FPO & GST ధృవీకరణ' : 'FPO & GST Verification'}</span>
          <span className="inline-flex items-center gap-1.5"><Layers className="h-4 w-4 text-[#E88B59]" /> {isTe ? 'ఉమ్మడి FPO లాట్లు' : 'Collective FPO Lots'}</span>
          <span className="inline-flex items-center gap-1.5"><PhoneCall className="h-4 w-4 text-[#D1A232]" /> {isTe ? '3-వే బేరసారాలు' : '3-Way Negotiation'}</span>
        </div>
      </div>

      {/* HOW IT WORKS */}
      <section id="how-it-works" className="mx-auto max-w-6xl px-4 py-16 sm:px-6">
        <div className="text-center">
          <h2 className="font-display text-3xl font-bold text-[#283B2A] sm:text-4xl">
            {isTe ? 'రైతుసారథి AI ఎలా పనిచేస్తుంది' : 'How RythuSaarathi AI works'}
          </h2>
          <p className="mt-2 text-base font-semibold text-[#5F705D]">
            {isTe ? 'పంట వివరాలు చెప్పడం నుండి ఖరారైన ఒప్పందం వరకు సులభమైన దశలు.' : 'Simple voice steps from harvest to confirmed deal.'}
          </p>
        </div>

        <div className="mt-10 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {steps.map((c) => (
            <div key={c.title} className={`rounded-3xl border-2 ${c.border} ${c.bg} p-6 shadow-subtle`}>
              <AgriculturalIllustration name={c.art} className="h-16 w-20" />
              <h3 className="mt-4 font-display text-xl font-bold text-[#283B2A]">{c.title}</h3>
              <p className="mt-1.5 text-sm font-semibold leading-relaxed text-[#283B2A]/80">{c.desc}</p>
            </div>
          ))}
        </div>
      </section>

      {/* THREE ROLE-SPECIFIC HELPERS */}
      <section className="border-t-2 border-[#D4E3C3] bg-white py-16">
        <div className="mx-auto max-w-6xl px-4 sm:px-6">
          <h2 className="text-center font-display text-3xl font-bold text-[#283B2A]">
            {isTe ? 'మీ రైతుసారథి AI సహాయకులు' : 'Meet your RythuSaarathi AI team'}
          </h2>
          <p className="mt-2 text-center text-sm font-semibold text-[#5F705D]">
            {isTe
              ? 'రైతులు, కొనుగోలుదారులు, FPOలు మరియు లైవ్ బేరసారాల కోసం ఒకే AI మిత్రుడు.'
              : 'One friendly agricultural robot tailored for farmers, buyers, FPOs, and live mediation.'}
          </p>
          <div className="mt-10 grid gap-6 md:grid-cols-3">
            {helpers.map((a) => (
              <div key={a.title} className="flex flex-col items-center rounded-3xl border-2 border-[#D4E3C3] bg-[#FFF9EC] p-6 text-center shadow-tactile">
                <RythuBotCharacter state="idle" variant={a.variant} size="md" />
                <h3 className="mt-3 font-display text-2xl font-bold text-[#283B2A]">{a.title}</h3>
                <p className="mt-1.5 text-sm font-semibold text-[#5F705D]">{a.desc}</p>
                <Link to={a.to} className="mt-5 w-full">
                  <Button variant={a.btn} className="w-full">{a.btnText}</Button>
                </Link>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* INDIAN CROPS SHOWCASE */}
      <section className="mx-auto max-w-6xl px-4 py-14 sm:px-6">
        <h2 className="text-center font-display text-2xl font-bold text-[#283B2A] sm:text-3xl">
          {isTe ? 'భారతీయ పంటలు & మార్కెట్ల కోసం' : 'Built for Indian crops & mandis'}
        </h2>
        <div className="mt-7 grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
          {cropCards.map((c) => (
            <div key={c.name} className="flex flex-col items-center rounded-2xl border-2 border-[#D4E3C3] bg-white p-3.5 text-center shadow-subtle">
              <AgriculturalIllustration name={c.name} className="h-14 w-16" label={c.title} />
              <p className="mt-2 font-display text-sm font-bold text-[#283B2A]">{isTe ? c.te : c.title}</p>
              <p className="text-[11px] font-bold text-[#5F705D] telugu-text">{isTe ? c.title : c.te}</p>
            </div>
          ))}
        </div>
      </section>

      {/* ROLE ENTRY CARDS */}
      <section className="mx-auto max-w-4xl px-4 pb-16 pt-2 text-center sm:px-6">
        <div className="grid grid-cols-3 gap-4 sm:gap-6">
          <Link to="/register" className="flex flex-col items-center rounded-2xl border-2 border-[#76B947] bg-[#E8F2DC] p-4 shadow-subtle transition hover:-translate-y-0.5">
            <AgriculturalIllustration name="farmer_field" className="h-12 w-14" />
            <p className="mt-2 font-display text-base font-bold text-[#283B2A]">{isTe ? 'రైతు' : 'Farmer'}</p>
          </Link>
          <Link to="/register" className="flex flex-col items-center rounded-2xl border-2 border-[#69C9E8] bg-[#E6F6FC] p-4 shadow-subtle transition hover:-translate-y-0.5">
            <AgriculturalIllustration name="buyer_trader" className="h-12 w-14" />
            <p className="mt-2 font-display text-base font-bold text-[#283B2A]">{isTe ? 'కొనుగోలుదారు' : 'Buyer'}</p>
          </Link>
          <Link to="/register" className="flex flex-col items-center rounded-2xl border-2 border-[#E88B59] bg-[#FDEEE5] p-4 shadow-subtle transition hover:-translate-y-0.5">
            <AgriculturalIllustration name="warehouse" className="h-12 w-14" />
            <p className="mt-2 font-display text-base font-bold text-[#283B2A]">{isTe ? 'FPO సంఘం' : 'FPO'}</p>
          </Link>
        </div>
      </section>

      {/* LEAF GREEN AGRICULTURAL FOOTER */}
      <footer className="border-t-2 border-[#275D29] bg-[#367C39] py-10 text-white">
        <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-6 px-4 sm:flex-row sm:px-6">
          <div className="text-center sm:text-left">
            <BrandLogo light />
            <p className="mt-2 text-xs font-bold text-[#E8F2DC]">
              {isTe ? 'మీ పంట. మీ ధర. మీ నిర్ణయం.' : 'Your crop. Your price. Your choice.'}
            </p>
          </div>
          <div className="flex flex-wrap justify-center gap-5 text-sm font-extrabold">
            <Link to="/voice" className="hover:text-[#F4C95D]">{isTe ? 'వాయిస్ ఏజెంట్' : 'RythuSaarathi Voice'}</Link>
            <Link to="/live" className="hover:text-[#F4C95D]">{isTe ? 'లైవ్ వేలాలు' : 'Live Auctions'}</Link>
            <Link to="/market-prices" className="hover:text-[#F4C95D]">{isTe ? 'మార్కెట్ ధరలు' : 'Market Prices'}</Link>
            <Link to="/login" className="hover:text-[#F4C95D]">{isTe ? 'లాగిన్' : 'Sign In'}</Link>
            <Link to="/admin" className="hover:text-[#F4C95D]">{isTe ? 'అడ్మిన్' : 'Admin'}</Link>
          </div>
        </div>
      </footer>
    </div>
  );
};
