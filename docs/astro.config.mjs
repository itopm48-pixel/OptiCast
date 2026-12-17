// @ts-check
import { defineConfig } from 'astro/config';
import starlight from '@astrojs/starlight';

// https://astro.build/config
export default defineConfig({
	integrations: [
		starlight({
			title: 'OptiCast',
			customCss: ['./src/styles/custom.css'],
			components: {
				Footer: './src/components/Footer.astro',
			},
			defaultLocale: 'root',
			locales: {
				root: { label: 'Español', lang: 'es' },
			},
			social: [
				{
					icon: 'github',
					label: 'GitHub',
					href: 'https://github.com/CarlosArguelloDev/OptiCast',
				},
			],
			sidebar: [
				{
					label: 'Inicio / Guías',
					items: [{ autogenerate: { directory: 'guides' } }],
				},
				{
					label: 'Referencia de Módulos y API',
					items: [{ autogenerate: { directory: 'reference' } }],
				},
			],
		}),
	],
});
