import Vue from 'vue';
import VueRouter from 'vue-router';

const Home = () => import('./views/Home.vue');
const Login = () => import('./views/Login.vue');
import { getEmployeeAuthStatus } from './util/employeeAuth';
import { getEmployeeSessionToken, setEmployeeSessionToken } from './util/awclient';

// Activity views for desktop
const Activity = () => import('./views/activity/Activity.vue');
const ActivityView = () => import('./views/activity/ActivityView.vue');

const Buckets = () => import('./views/Buckets.vue');
const Bucket = () => import('./views/Bucket.vue');
const QueryExplorer = () => import('./views/QueryExplorer.vue');
const Timeline = () => import('./views/Timeline.vue');
const Trends = () => import('./views/Trends.vue');
const Settings = () => import('./views/settings/Settings.vue');
const CategoryBuilder = () => import('./views/settings/CategoryBuilder.vue');
const Stopwatch = () => import('./views/Stopwatch.vue');
const WorkReport = () => import('./views/WorkReport.vue');
const BillingView = () => import('./views/BillingView.vue');
const AISummaryView = () => import('./views/AISummaryView.vue');
const Alerts = () => import('./views/Alerts.vue');
const Search = () => import('./views/Search.vue');
const Report = () => import('./views/Report.vue');
const LiveView = () => import('./views/workforce/LiveView.vue');
const EmployeesView = () => import('./views/workforce/EmployeesView.vue');
const EmployeeReportView = () => import('./views/workforce/EmployeeReportView.vue');
const ReportsView = () => import('./views/workforce/ReportsView.vue');
const AlertsView = () => import('./views/workforce/AlertsView.vue');
const AdminsView = () => import('./views/workforce/AdminsView.vue');
const TimespiralView = () => import('./views/TimespiralView.vue');
const Dev = () => import('./views/Dev.vue');
const Graph = () => import('./views/Graph.vue');
const NotFound = () => import('./views/NotFound.vue');

Vue.use(VueRouter);

const router = new VueRouter({
  routes: [
    {
      path: '/',
      redirect: _to => {
        return localStorage.landingpage || '/workforce/live';
      },
    },
    { path: '/login', component: Login, meta: { public: true } },
    { path: '/home', component: Home },
    { path: '/workforce', redirect: '/workforce/live' },
    { path: '/workforce/live', component: LiveView },
    { path: '/workforce/employees', component: EmployeesView },
    { path: '/workforce/employees/:employeeId', component: EmployeeReportView, props: true },
    { path: '/workforce/reports', component: ReportsView },
    { path: '/workforce/alerts', component: AlertsView },
    { path: '/workforce/admins', component: AdminsView },
    {
      path: '/activity/:host/:periodLength?/:date?',
      component: Activity,
      props: true,
      children: [
        {
          path: 'view/:view_id?',
          meta: { subview: 'view' },
          name: 'activity-view',
          component: ActivityView,
          props: true,
        },
        // Unspecified should redirect to summary view is the summary view
        // (needs to be last since otherwise it'll always match first)
        {
          path: '',
          redirect: 'view/',
        },
      ],
    },
    { path: '/buckets', component: Buckets },
    { path: '/buckets/:id', component: Bucket, props: true },
    { path: '/timeline', component: Timeline, meta: { fullContainer: true } },
    { path: '/trends', component: Trends, meta: { fullContainer: true } },
    { path: '/trends/:host', component: Trends, meta: { fullContainer: true } },
    { path: '/report', component: Report },
    { path: '/query', component: QueryExplorer },
    { path: '/alerts', component: Alerts },
    { path: '/timespiral', component: TimespiralView },
    { path: '/settings', component: Settings },
    { path: '/category-builder', component: CategoryBuilder },
    // Keep old URL working for bookmarks / external links.
    { path: '/settings/category-builder', redirect: '/category-builder' },
    // :group lets the active settings panel survive reloads / be linkable.
    // The matcher excludes 'category-builder' so the more specific route above
    // wins; new groups added in Settings.vue should also be added here.
    {
      path: '/settings/:group(general|appearance|categorization|privacy|developer|notifications)',
      component: Settings,
      props: true,
    },
    { path: '/stopwatch', component: Stopwatch },
    { path: '/work-report', component: WorkReport },
    { path: '/billing', component: BillingView },
    { path: '/analysis/activity', component: AISummaryView },
    { path: '/search', component: Search },
    { path: '/graph', component: Graph },
    { path: '/dev', component: Dev },
    // NOTE: Will break with Vue 3: https://stackoverflow.com/questions/40193634/vue-router-redirect-on-page-not-found-404/64186073#64186073
    {
      path: '*',
      component: NotFound,
    },
  ],
});

router.beforeEach(async (to, _from, next) => {
  if (to.matched.some(route => route.meta.public)) {
    next();
    return;
  }
  if (!getEmployeeSessionToken()) {
    next({ path: '/login', query: { redirect: to.fullPath } });
    return;
  }
  try {
    const authStatus = await getEmployeeAuthStatus();
    if (authStatus.authenticated) {
      next();
      return;
    }
  } catch (_error) {
    // Login view reports configuration and database availability errors.
  }
  setEmployeeSessionToken(null);
  next({ path: '/login', query: { redirect: to.fullPath } });
});

export default router;
