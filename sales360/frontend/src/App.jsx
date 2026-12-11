import { Navigate, Route, Routes } from 'react-router-dom'
import { Compass } from 'lucide-react'
import AppLayout from './components/layout/AppLayout'
import { EmptyState } from './components/common/ui'
import { ClientRoute, ProtectedRoute, PublicOnly, RequirePerm } from './routes/guards'
import { AcceptInvitePage, ForgotPasswordPage, LoginPage, RegisterPage, ResetPasswordPage } from './pages/auth/AuthPages'
import Dashboard from './pages/dashboard/Dashboard'
import LeadsList from './pages/leads/LeadsList'
import LeadDetail from './pages/leads/LeadDetail'
import { OpportunitiesList, OpportunityDetail } from './pages/opportunities/Opportunities'
import Pipeline from './pages/opportunities/Pipeline'
import { ProposalDetail, ProposalsList } from './pages/proposals/Proposals'
import { CompaniesList, CompanyDetail, ContactsList, Renewals } from './pages/clients/Clients'
import FollowUps from './pages/tasks/FollowUps'
import Communications from './pages/communication/Communications'
import { OnboardingDetail, OnboardingList } from './pages/onboarding/Onboarding'
import Services from './pages/services/Services'
import { TicketDetail, TicketsList } from './pages/support/Support'
import { InvoiceDetail, InvoiceForm, InvoicesList } from './pages/invoices/Invoices'
import Payments from './pages/payments/Payments'
import Reports from './pages/reports/Reports'
import Team from './pages/team/Team'
import Settings from './pages/settings/Settings'
import Notifications from './pages/notifications/Notifications'
import { PortalHome, PortalInvoices, PortalLayout, PortalProposals, PortalTicket, PortalTickets } from './pages/portal/Portal'

const guard = (perms, el) => <RequirePerm perms={perms}>{el}</RequirePerm>

function NotFound() {
  return <EmptyState icon={Compass} title="Page not found" description="The page you’re looking for doesn’t exist or was moved." action={<a className="btn-primary" href="/">Go to dashboard</a>} />
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<PublicOnly><LoginPage /></PublicOnly>} />
      <Route path="/register" element={<PublicOnly><RegisterPage /></PublicOnly>} />
      <Route path="/forgot-password" element={<ForgotPasswordPage />} />
      <Route path="/reset-password" element={<ResetPasswordPage />} />
      <Route path="/accept-invite" element={<AcceptInvitePage />} />

      <Route path="/portal" element={<ClientRoute><PortalLayout /></ClientRoute>}>
        <Route index element={<PortalHome />} />
        <Route path="tickets" element={<PortalTickets />} />
        <Route path="tickets/:id" element={<PortalTicket />} />
        <Route path="proposals" element={<PortalProposals />} />
        <Route path="invoices" element={<PortalInvoices />} />
      </Route>

      <Route element={<ProtectedRoute><AppLayout /></ProtectedRoute>}>
        <Route index element={<Dashboard />} />
        <Route path="leads" element={guard(['leads.view_all', 'leads.view_own'], <LeadsList />)} />
        <Route path="leads/:id" element={guard(['leads.view_all', 'leads.view_own'], <LeadDetail />)} />
        <Route path="opportunities" element={guard(['opps.view'], <OpportunitiesList />)} />
        <Route path="opportunities/:id" element={guard(['opps.view'], <OpportunityDetail />)} />
        <Route path="pipeline" element={guard(['opps.view'], <Pipeline />)} />
        <Route path="proposals" element={guard(['proposals.view'], <ProposalsList />)} />
        <Route path="proposals/:id" element={guard(['proposals.view'], <ProposalDetail />)} />
        <Route path="contacts" element={guard(['clients.view'], <ContactsList />)} />
        <Route path="companies" element={guard(['clients.view'], <CompaniesList />)} />
        <Route path="companies/:id" element={guard(['clients.view'], <CompanyDetail />)} />
        <Route path="renewals" element={guard(['clients.view'], <Renewals />)} />
        <Route path="follow-ups" element={guard(['tasks.manage'], <FollowUps />)} />
        <Route path="communication" element={guard(['comms.view'], <Communications />)} />
        <Route path="onboarding" element={guard(['onboarding.view'], <OnboardingList />)} />
        <Route path="onboarding/:id" element={guard(['onboarding.view'], <OnboardingDetail />)} />
        <Route path="services" element={guard(['services.view'], <Services />)} />
        <Route path="support" element={guard(['tickets.view'], <TicketsList />)} />
        <Route path="support/:id" element={guard(['tickets.view'], <TicketDetail />)} />
        <Route path="invoices" element={guard(['invoices.view'], <InvoicesList />)} />
        <Route path="invoices/new" element={guard(['invoices.manage'], <InvoiceForm />)} />
        <Route path="invoices/:id" element={guard(['invoices.view'], <InvoiceDetail />)} />
        <Route path="invoices/:id/edit" element={guard(['invoices.manage'], <InvoiceForm />)} />
        <Route path="payments" element={guard(['payments.view'], <Payments />)} />
        <Route path="reports" element={guard(['reports.view'], <Reports />)} />
        <Route path="team" element={guard(['users.view'], <Team />)} />
        <Route path="settings" element={<Settings />} />
        <Route path="notifications" element={<Notifications />} />
        <Route path="dashboard" element={<Navigate to="/" replace />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  )
}
