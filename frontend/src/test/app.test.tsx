import { render, screen, fireEvent } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import { AppProvider } from '../contexts/AppContext';
import { LandingPage } from '../pages/LandingPage';
import { LoginPage } from '../pages/AuthPages';
import { VoiceOrb } from '../components/VoiceOrb';
import { RythuBotCharacter } from '../components/RythuBot';
import { AgriculturalIllustration } from '../components/AgriculturalIllustration';
import { formatINR, formatKg, statusColor } from '../services/api';

describe('RythuSaarathi AI frontend core', () => {
  it('formats INR and kg consistently', () => {
    expect(formatINR(328000)).toContain('3,28,000');
    expect(formatKg(2000)).toBe('2,000 kg');
    expect(statusColor('COMPLETED')).toContain('emerald');
    expect(statusColor('DISPUTED')).toContain('red');
  });

  it('renders original RythuSaarathi AI landing page with RythuBot and Telugu switch', () => {
    render(
      <AppProvider>
        <MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
          <LandingPage />
        </MemoryRouter>
      </AppProvider>
    );
    expect(screen.getByText(/Better prices begin with a conversation\./i)).toBeInTheDocument();
    expect(screen.getByText(/I ALREADY HAVE AN ACCOUNT/i)).toBeInTheDocument();
    expect(screen.getByText(/Meet your RythuSaarathi AI team/i)).toBeInTheDocument();

    const toggles = screen.getAllByLabelText(/Toggle language/i);
    fireEvent.click(toggles[0]);
    expect(screen.getByText(/మంచి ధర ఒక సంభాషణతోనే మొదలవుతుంది\./)).toBeInTheDocument();
  });

  it('renders VoiceOrb accessible state label using RythuBot', () => {
    render(<VoiceOrb stage="listening" audioLevel={0.4} interactive />);
    expect(screen.getByRole('button', { name: /Listening/i })).toBeInTheDocument();
  });

  it('renders RythuBot role variants, real buyer badge count, and agricultural illustrations', () => {
    render(
      <div>
        <RythuBotCharacter state="buyers_found" variant="broker" badgeCount={3} />
        <AgriculturalIllustration name="red_chilli" label="Guntur Red Chilli" />
      </div>
    );
    expect(screen.getByRole('img', { name: /RythuSaarathi \(broker, buyers found\)/i })).toBeInTheDocument();
    expect(screen.getByText('3')).toBeInTheDocument();
    expect(screen.getByRole('img', { name: /Guntur Red Chilli/i })).toBeInTheDocument();
  });

  it('renders login page for real registered accounts', () => {
    render(
      <AppProvider>
        <MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
          <LoginPage />
        </MemoryRouter>
      </AppProvider>
    );
    expect(screen.getAllByText(/Real Registered Accounts Only/i).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByPlaceholderText(/Enter registered phone or email/i)).toBeInTheDocument();
  });
});
