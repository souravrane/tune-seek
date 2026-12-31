import nextVitals from "eslint-config-next/core-web-vitals";

const eslintConfig = [{ ignores: [".next/**", "out/**"] }, ...nextVitals];

export default eslintConfig;
