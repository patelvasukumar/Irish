/**
 * Profile form and professional career dashboard. Used to write a resume when
 * the user has none, and by the apply agent to fill job applications (plus the
 * saved answers below).
 */

import Ionicons from '@expo/vector-icons/Ionicons';
import React, { useCallback, useRef, useState } from 'react';
import { LayoutChangeEvent, ScrollView, StyleSheet, Text, View } from 'react-native';

import {
  Banner,
  Button,
  Card,
  Chip,
  ChipRow,
  Dialog,
  Loading,
  MarkdownView,
  Muted,
  Row,
  Screen,
  spacing,
  colors,
  font,
  radius,
  TextField,
} from '@common/dependent';

import { useAction, useLoader } from '../../services/dependent/hooks';
import { useApi } from '../../services/dependent/settings';
import { splitList } from '../../services/independent/format';

import {
  EMPTY_PROFILE,
  Education,
  Experience,
  Profile,
  Project,
} from '../../services/independent/types';
import {
  completenessTitle,
  profileCompleteness,
  ProfileSection,
} from '../independent/profileCompleteness';
import { SavedAnswersCard } from './SavedAnswersCard';

const half = { flex: 1, minWidth: 160 } as const;

export default function ProfileScreen() {
  const api = useApi();

  const { data, error, loading } = useLoader(
    useCallback(() => api.profile(), [api])
  );

  if (loading && !data) {
    return <Loading label="Loading profile..." />;
  }

  return (
    <ProfileForm
      key={data ? 'loaded' : 'empty'}
      initial={{
        ...EMPTY_PROFILE,
        ...(data ?? {}),
      } as Profile}
      error={error}
    />
  );
}

function ProfileForm({
  initial,
  error,
}: {
  initial: Profile;
  error: string | null;
}) {
  const api = useApi();
  const { busy, run } = useAction();

  const [p, setP] = useState<Profile>(initial);

  const [skillsText, setSkillsText] = useState(
    initial.skills.join(', ')
  );

  const [certsText, setCertsText] = useState(
    initial.certifications.join(', ')
  );

  const [preview, setPreview] =
    useState<string | null>(null);

  // Completeness hints: tapping a hint scrolls to its section.
  const scroll = useRef<React.ComponentRef<typeof ScrollView>>(null);
  const sectionY = useRef<Partial<Record<ProfileSection, number>>>({});
  const record = (section: ProfileSection, e: LayoutChangeEvent) => {
    sectionY.current[section] = e.nativeEvent.layout.y;
  };
  const jumpTo = (section: ProfileSection) => {
    const y = sectionY.current[section];
    if (y !== undefined) scroll.current?.scrollTo({ y: Math.max(0, y - spacing.md), animated: true });
  };

  const set =
    <K extends keyof Profile>(k: K) =>
    (v: Profile[K]) =>
      setP((prev) => ({
        ...prev,
        [k]: v,
      }));

  const save = async () => {
    const clean = (list: string[]) =>
      list.map((s) => s.trim()).filter(Boolean);

    const body: Profile = {
      ...p,
      skills: splitList(skillsText),
      certifications: splitList(certsText),

      experience: p.experience.map((e) => ({
        ...e,
        bullets: clean(e.bullets),
      })),

      projects: p.projects.map((pr) => ({
        ...pr,
        technologies: clean(pr.technologies),
      })),
    };

    const saved = await run(
      'save',
      () => api.saveProfile(body),
      'Profile saved'
    );

    if (saved) {
      setP({ ...EMPTY_PROFILE, ...saved });
    }

    return saved;
  };

  const showPreview = async () => {
    const saved = await save();

    if (!saved) return;

    const r = await run(
      'preview',
      () => api.profilePreview()
    );

    if (r) {
      setPreview(r.text);
    }
  };

  // Dynamic profile information

  const skills = splitList(skillsText);
  const certifications = splitList(certsText);

  const initials =
    p.full_name
      .trim()
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((word) => word.charAt(0).toUpperCase())
      .join('') || 'ME';

  // Same rules as the completeness tests (profileCompleteness.ts).
  const { percent: completion, missing } = profileCompleteness(p, skills);

  return (
    <Screen
      scrollRef={scroll}
      title="My Profile"
      subtitle="Build your professional profile and create personalized resumes."
      actions={
        <>
          <Button
            title="Preview resume"
            variant="secondary"
            icon="eye-outline"
            small
            loading={busy === 'preview'}
            disabled={!p.full_name.trim() || !!busy}
            onPress={showPreview}
          />

          <Button
            title="Save profile"
            icon="save-outline"
            small
            loading={busy === 'save'}
            disabled={!!busy}
            onPress={save}
          />
        </>
      }
    >
      {error && (
        <Banner tone="danger" message={error} />
      )}

      {/* Professional profile banner */}

      <View style={styles.hero}>
        <Text style={styles.eyebrow}>
          YOUR CAREER WORKSPACE
        </Text>

        <View style={styles.profileHeader}>
          <View style={styles.avatar}>
            <Text style={styles.avatarText}>
              {initials}
            </Text>
          </View>

          <View style={styles.profileInfo}>
            <Text style={styles.heroTitle}>
              {p.full_name.trim() || 'Your professional profile'}
            </Text>

            <Text style={styles.heroSubtitle}>
              Build your career identity with Irish.
            </Text>

            {Boolean(p.city || p.province) && (
              <View style={styles.location}>
                <Ionicons
                  name="location-outline"
                  size={17}
                  color="#6EE7B7"
                />

                <Text style={styles.locationText}>
                  {[p.city, p.province]
                    .filter(Boolean)
                    .join(', ')}
                </Text>
              </View>
            )}
          </View>
        </View>

        <View style={styles.progressSection}>
          <View style={styles.progressHeader}>
            <Text style={styles.progressLabel}>
              Profile completion
            </Text>

            <Text style={styles.progressPercent}>
              {completion}%
            </Text>
          </View>

          <View
            style={styles.progressTrack}
            accessible
            accessibilityRole="progressbar"
            accessibilityLabel={completenessTitle(completion)}
            accessibilityValue={{ min: 0, max: 100, now: completion, text: `${completion} percent` }}
          >
            <View
              style={[
                styles.progressFill,
                { width: `${completion}%` },
              ]}
            />
          </View>

          <Text style={styles.progressHint}>
            {completion === 100
              ? 'All suggested profile sections are complete.'
              : 'Complete more sections to build a stronger professional profile.'}
          </Text>

          {missing.length > 0 && (
            <ChipRow>
              {missing.map((m) => (
                <Chip
                  key={m.key}
                  label={m.hint}
                  icon="add-circle-outline"
                  tone="info"
                  onPress={() => jumpTo(m.section)}
                />
              ))}
            </ChipRow>
          )}
        </View>
      </View>

      {/* Profile statistics */}

      <View style={styles.statsRow}>
        {[
          {
            label: 'Skills',
            value: skills.length,
            icon: 'code-slash-outline' as const,
          },
          {
            label: 'Experience',
            value: p.experience.length,
            icon: 'briefcase-outline' as const,
          },
          {
            label: 'Education',
            value: p.education.length,
            icon: 'school-outline' as const,
          },
          {
            label: 'Projects',
            value: p.projects.length,
            icon: 'construct-outline' as const,
          },
        ].map((item) => (
          <View key={item.label} style={styles.stat}>
            <View style={styles.statIcon}>
              <Ionicons
                name={item.icon}
                size={24}
                color={colors.primaryDark}
              />
            </View>

            <Text style={styles.statValue}>
              {item.value}
            </Text>

            <Text style={styles.statLabel}>
              {item.label}
            </Text>
          </View>
        ))}
      </View>

      {/* Personal information */}

      <View onLayout={(e) => record('contact', e)}>
      <Card
        title="Personal information"
        subtitle="Your contact details and professional links"
        icon="person-outline"
      >
        <TextField
          label="Full name *"
          placeholder="Enter your full name"
          value={p.full_name}
          onChangeText={set('full_name')}
          autoComplete="name"
        />

        <Row>
          <View style={half}>
            <TextField
              label="Email address"
              placeholder="you@example.com"
              value={p.email ?? ''}
              onChangeText={set('email')}
              keyboardType="email-address"
              autoCapitalize="none"
              autoComplete="email"
            />
          </View>

          <View style={half}>
            <TextField
              label="Phone number"
              value={p.phone ?? ''}
              onChangeText={set('phone')}
              keyboardType="phone-pad"
              autoComplete="tel"
            />
          </View>
        </Row>

        <Row>
          <View style={half}>
            <TextField
              label="City"
              placeholder="Ottawa"
              value={p.city ?? ''}
              onChangeText={set('city')}
            />
          </View>

          <View style={half}>
            <TextField
              label="Province"
              placeholder="Ontario"
              value={p.province ?? ''}
              onChangeText={set('province')}
            />
          </View>
        </Row>

        <TextField
          label="Street address"
          hint="Only used to fill job applications"
          placeholder="1385 Woodroffe Ave"
          value={p.address ?? ''}
          onChangeText={set('address')}
          autoComplete="street-address"
        />

        <Row>
          <View style={half}>
            <TextField
              label="Postal code"
              placeholder="K2G 1V8"
              value={p.postal_code ?? ''}
              onChangeText={set('postal_code')}
              autoCapitalize="characters"
              autoComplete="postal-code"
            />
          </View>

          <View style={half}>
            <TextField
              label="Country"
              placeholder="Canada"
              value={p.country ?? ''}
              onChangeText={set('country')}
            />
          </View>
        </Row>

        <View style={styles.divider} />

        <Text style={styles.subheading}>
          Professional links
        </Text>

        <Row>
          <View style={half}>
            <TextField
              label="LinkedIn"
              placeholder="LinkedIn profile URL"
              value={p.linkedin ?? ''}
              onChangeText={set('linkedin')}
              autoCapitalize="none"
            />
          </View>

          <View style={half}>
            <TextField
              label="GitHub"
              placeholder="GitHub profile URL"
              value={p.github ?? ''}
              onChangeText={set('github')}
              autoCapitalize="none"
            />
          </View>
        </Row>
      </Card>
      </View>

      {/* Professional summary */}

      <View style={styles.sectionGroup} onLayout={(e) => record('summary', e)}>
      <Card
        title="Professional summary"
        subtitle="Introduce yourself to potential employers"
        icon="document-text-outline"
      >
        <TextField
          label="About you"
          lines={4}
          value={p.summary}
          onChangeText={set('summary')}
          placeholder="Describe your background, strengths, experience and career goals."
        />

        <View style={styles.tipBox}>
          <Ionicons
            name="bulb-outline"
            size={22}
            color={colors.primaryDark}
          />

          <View style={{ flex: 1 }}>
            <Text style={styles.tipTitle}>
              Profile tip
            </Text>

            <Muted>
              Write two or three sentences highlighting
              your strongest skills and professional goals.
            </Muted>
          </View>
        </View>
      </Card>

      {/* Technical skills */}

      <Card
        title="Skills and certifications"
        subtitle="Highlight your technical and professional abilities"
        icon="sparkles-outline"
      >
        <TextField
          label="Skills"
          hint="Separate each skill with a comma"
          value={skillsText}
          onChangeText={setSkillsText}
          placeholder="Python, Java, React, SQL, Git"
        />

        {skills.length > 0 && (
          <View style={styles.chipRow}>
            {skills.map((skill, index) => (
              <View
                key={`${skill}-${index}`}
                style={styles.skillChip}
              >
                <Ionicons
                  name="checkmark-circle-outline"
                  size={16}
                  color={colors.primaryDark}
                />

                <Text style={styles.skillText}>
                  {skill}
                </Text>
              </View>
            ))}
          </View>
        )}

        <View style={styles.divider} />

        <TextField
          label="Certifications"
          hint="Separate each certification with a comma"
          value={certsText}
          onChangeText={setCertsText}
          placeholder="AWS, Cisco, Microsoft Azure"
        />

        {certifications.length > 0 && (
          <View style={styles.chipRow}>
            {certifications.map((cert, index) => (
              <View
                key={`${cert}-${index}`}
                style={styles.skillChip}
              >
                <Ionicons
                  name="ribbon-outline"
                  size={16}
                  color={colors.primaryDark}
                />

                <Text style={styles.skillText}>
                  {cert}
                </Text>
              </View>
            ))}
          </View>
        )}
      </Card>
      </View>

      {/* Work experience */}

      <View onLayout={(e) => record('experience', e)}>
      <ListCard<Experience>
        title="Work experience"
        subtitle="Showcase your professional experience"
        icon="briefcase-outline"
        items={p.experience}
        onChange={set('experience')}
        empty={{
          title: '',
          company: '',
          location: '',
          start: '',
          end: '',
          bullets: [],
        }}
        addLabel="Add job"
        render={(e, update) => (
          <>
            <Row>
              <View style={half}>
                <TextField
                  label="Job title"
                  value={e.title}
                  onChangeText={(title) =>
                    update({ title })
                  }
                />
              </View>

              <View style={half}>
                <TextField
                  label="Company"
                  value={e.company}
                  onChangeText={(company) =>
                    update({ company })
                  }
                />
              </View>
            </Row>

            <Row>
              <View style={half}>
                <TextField
                  label="Start date"
                  placeholder="2023"
                  value={e.start}
                  onChangeText={(start) =>
                    update({ start })
                  }
                />
              </View>

              <View style={half}>
                <TextField
                  label="End date"
                  placeholder="Present"
                  value={e.end ?? ''}
                  onChangeText={(end) =>
                    update({ end })
                  }
                />
              </View>

              <View style={half}>
                <TextField
                  label="Location"
                  value={e.location ?? ''}
                  onChangeText={(location) =>
                    update({ location })
                  }
                />
              </View>
            </Row>

            <TextField
              label="Responsibilities and achievements"
              hint="One achievement per line"
              lines={4}
              value={e.bullets.join('\n')}
              onChangeText={(t) =>
                update({ bullets: t.split('\n') })
              }
            />
          </>
        )}
      />
      </View>

      {/* Education */}

      <View onLayout={(e) => record('education', e)}>
      <ListCard<Education>
        title="Education"
        subtitle="Add your academic qualifications"
        icon="school-outline"
        items={p.education}
        onChange={set('education')}
        empty={{
          credential: '',
          institution: '',
          start: '',
          end: '',
        }}
        addLabel="Add education"
        render={(e, update) => (
          <>
            <Row>
              <View style={half}>
                <TextField
                  label="Credential or program"
                  placeholder="Computer Programming Diploma"
                  value={e.credential}
                  onChangeText={(credential) =>
                    update({ credential })
                  }
                />
              </View>

              <View style={half}>
                <TextField
                  label="Institution"
                  placeholder="Algonquin College"
                  value={e.institution}
                  onChangeText={(institution) =>
                    update({ institution })
                  }
                />
              </View>
            </Row>

            <Row>
              <View style={half}>
                <TextField
                  label="Start date"
                  value={e.start}
                  onChangeText={(start) =>
                    update({ start })
                  }
                />
              </View>

              <View style={half}>
                <TextField
                  label="End date"
                  placeholder="Present"
                  value={e.end ?? ''}
                  onChangeText={(end) =>
                    update({ end })
                  }
                />
              </View>
            </Row>
          </>
        )}
      />
      </View>

      {/* Projects */}

      <View onLayout={(e) => record('projects', e)}>
      <ListCard<Project>
        title="Projects"
        subtitle="Demonstrate your practical skills and achievements"
        icon="construct-outline"
        items={p.projects}
        onChange={set('projects')}
        empty={{
          name: '',
          description: '',
          technologies: [],
        }}
        addLabel="Add project"
        render={(pr, update) => (
          <>
            <TextField
              label="Project name"
              value={pr.name}
              onChangeText={(name) =>
                update({ name })
              }
            />

            <TextField
              label="Project description"
              lines={3}
              value={pr.description}
              onChangeText={(description) =>
                update({ description })
              }
            />

            <TextField
              label="Technologies used"
              hint="Separate with commas"
              value={pr.technologies.join(', ')}
              onChangeText={(t) =>
                update({
                  technologies: t
                    .split(',')
                    .map((x) => x.trimStart()),
                })
              }
            />
          </>
        )}
      />
      </View>

      {/* Final save section */}

      <Card>
        <View style={styles.saveSection}>
          <View style={styles.saveIcon}>
            <Ionicons
              name="shield-checkmark-outline"
              size={28}
              color={colors.primaryDark}
            />
          </View>

          <View style={{ flex: 1, minWidth: 160, gap: 4 }}>
            <Text style={styles.subheading}>
              Keep your profile up to date
            </Text>

            <Muted>
              Irish uses your saved profile to create
              personalized resumes for job applications.
            </Muted>
          </View>
        </View>

        <Row>
          <Button
            title="Save profile"
            icon="save-outline"
            loading={busy === 'save'}
            disabled={!!busy}
            onPress={save}
          />

          <Button
            title="Preview resume"
            icon="eye-outline"
            variant="secondary"
            loading={busy === 'preview'}
            disabled={!p.full_name.trim() || !!busy}
            onPress={showPreview}
          />
        </Row>
      </Card>

      <SavedAnswersCard />

      {/* Resume preview dialog */}

      <Dialog
        visible={preview !== null}
        title="Resume from your profile"
        onClose={() => setPreview(null)}
        wide
      >
        <View style={styles.tipBox}>
          <Ionicons
            name="document-text-outline"
            size={24}
            color={colors.primaryDark}
          />

          <View style={{ flex: 1 }}>
            <Muted>
              This is the resume Irish uses when you
              select Profile in the Tailor tab.
            </Muted>
          </View>
        </View>

        {preview ? (
          <MarkdownView text={preview} />
        ) : null}
      </Dialog>
    </Screen>
  );
}

/** Reusable editable section for experience,
 * education and projects.
 */

function ListCard<T>({
  title,
  subtitle,
  icon,
  items,
  onChange,
  empty,
  addLabel,
  render,
}: {
  title: string;
  subtitle?: string;
  icon: React.ComponentProps<typeof Card>['icon'];
  items: T[];
  onChange: (items: T[]) => void;
  empty: T;
  addLabel: string;
  render: (
    item: T,
    update: (patch: Partial<T>) => void
  ) => React.ReactNode;
}) {
  return (
    <Card
      title={title}
      subtitle={subtitle}
      icon={icon}
      action={
        <Button
          title={addLabel}
          icon="add"
          variant="secondary"
          small
          onPress={() =>
            onChange([...items, { ...empty }])
          }
        />
      }
    >
      {items.length === 0 && (
        <View style={styles.emptyState}>
          <View style={styles.emptyIcon}>
            <Ionicons
              name={icon ?? 'add-circle-outline'}
              size={30}
              color={colors.primaryDark}
            />
          </View>

          <Text style={styles.emptyTitle}>
            Nothing added yet
          </Text>

          <Text style={styles.emptyText}>
            Add an entry to strengthen your professional
            profile.
          </Text>

          <Button
            title={addLabel}
            icon="add"
            variant="secondary"
            small
            onPress={() =>
              onChange([...items, { ...empty }])
            }
          />
        </View>
      )}

      {items.map((item, i) => (
        <View key={i} style={styles.listItem}>
          <View style={styles.itemHeader}>
            <View style={styles.itemNumber}>
              <Text style={styles.itemNumberText}>
                {i + 1}
              </Text>
            </View>

            <Text style={styles.itemTitle}>
              Entry {i + 1}
            </Text>

            <Button
              title="Remove"
              variant="danger"
              icon="trash-outline"
              small
              onPress={() =>
                onChange(
                  items.filter((_, j) => j !== i)
                )
              }
            />
          </View>

          {render(item, (patch) =>
            onChange(
              items.map((x, j) =>
                j === i ? { ...x, ...patch } : x
              )
            )
          )}
        </View>
      ))}
    </Card>
  );
}

const styles = StyleSheet.create({
  sectionGroup: {
    gap: spacing.lg,
  },

  hero: {
    backgroundColor: colors.sidebar,
    padding: spacing.xxl,
    borderRadius: radius.lg,
    gap: spacing.lg,
  },

  eyebrow: {
    color: '#6EE7B7',
    fontSize: font.tiny,
    fontWeight: '700',
    letterSpacing: 1.5,
  },

  profileHeader: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    gap: spacing.lg,
  },

  avatar: {
    width: 88,
    height: 88,
    borderRadius: 44,
    backgroundColor: colors.sidebarActive,
    borderWidth: 2,
    borderColor: '#34D399',
    alignItems: 'center',
    justifyContent: 'center',
  },

  avatarText: {
    color: '#FFFFFF',
    fontSize: 32,
    fontWeight: '800',
  },

  profileInfo: {
    flex: 1,
    minWidth: 160,
    gap: spacing.sm,
  },

  heroTitle: {
    color: '#FFFFFF',
    fontSize: font.title,
    fontWeight: '800',
  },

  heroSubtitle: {
    color: '#B6CEC5',
    fontSize: font.body,
    lineHeight: 22,
  },

  location: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.xs,
  },

  locationText: {
    color: '#6EE7B7',
    fontSize: font.small,
  },

  progressSection: {
    gap: spacing.sm,
  },

  progressHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },

  progressLabel: {
    color: '#FFFFFF',
    fontSize: font.body,
    fontWeight: '600',
  },

  progressPercent: {
    color: '#6EE7B7',
    fontSize: font.h2,
    fontWeight: '800',
  },

  progressTrack: {
    height: 10,
    backgroundColor: colors.sidebarActive,
    borderRadius: radius.pill,
    overflow: 'hidden',
  },

  progressFill: {
    height: 10,
    backgroundColor: '#34D399',
    borderRadius: radius.pill,
  },

  progressHint: {
    color: '#B6CEC5',
    fontSize: font.small,
    lineHeight: 20,
  },

  statsRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.md,
  },

  stat: {
    flex: 1,
    minWidth: 135,
    backgroundColor: colors.surface,
    padding: spacing.lg,
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: colors.border,
    gap: spacing.sm,
  },

  statIcon: {
    width: 46,
    height: 46,
    borderRadius: radius.md,
    backgroundColor: colors.primaryTint,
    alignItems: 'center',
    justifyContent: 'center',
  },

  statValue: {
    color: colors.text,
    fontSize: font.title,
    fontWeight: '800',
  },

  statLabel: {
    color: colors.textMuted,
    fontSize: font.small,
    fontWeight: '500',
  },

  divider: {
    height: 1,
    backgroundColor: colors.border,
    marginVertical: spacing.xs,
  },

  subheading: {
    color: colors.text,
    fontSize: font.h3,
    fontWeight: '700',
  },

  tipBox: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: colors.primaryTint,
    padding: spacing.md,
    borderRadius: radius.md,
    gap: spacing.md,
  },

  tipTitle: {
    color: colors.primaryDark,
    fontSize: font.body,
    fontWeight: '700',
    marginBottom: 4,
  },

  chipRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.sm,
  },

  skillChip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    backgroundColor: colors.primaryTint,
    borderWidth: 1,
    borderColor: colors.primarySoft,
    borderRadius: radius.pill,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.sm,
  },

  skillText: {
    color: colors.primaryDark,
    fontSize: font.small,
    fontWeight: '600',
  },

  emptyState: {
    alignItems: 'center',
    justifyContent: 'center',
    padding: spacing.xl,
    borderRadius: radius.md,
    backgroundColor: colors.background,
    borderWidth: 1,
    borderStyle: 'dashed',
    borderColor: colors.border,
    gap: spacing.sm,
  },

  emptyIcon: {
    width: 60,
    height: 60,
    borderRadius: 30,
    backgroundColor: colors.primarySoft,
    alignItems: 'center',
    justifyContent: 'center',
  },

  emptyTitle: {
    color: colors.text,
    fontSize: font.h3,
    fontWeight: '700',
    textAlign: 'center',
  },

  emptyText: {
    color: colors.textMuted,
    fontSize: font.small,
    textAlign: 'center',
    marginBottom: spacing.sm,
  },

  listItem: {
    backgroundColor: colors.background,
    padding: spacing.lg,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.border,
    gap: spacing.md,
  },

  itemHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    flexWrap: 'wrap',
    gap: spacing.sm,
    marginBottom: spacing.sm,
  },

  itemNumber: {
    width: 34,
    height: 34,
    borderRadius: radius.sm,
    backgroundColor: colors.primarySoft,
    alignItems: 'center',
    justifyContent: 'center',
  },

  itemNumberText: {
    color: colors.primaryDark,
    fontSize: font.body,
    fontWeight: '800',
  },

  itemTitle: {
    flex: 1,
    color: colors.text,
    fontSize: font.body,
    fontWeight: '700',
  },

  saveSection: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    gap: spacing.md,
  },

  saveIcon: {
    width: 56,
    height: 56,
    borderRadius: radius.md,
    backgroundColor: colors.primaryTint,
    alignItems: 'center',
    justifyContent: 'center',
  },
});
