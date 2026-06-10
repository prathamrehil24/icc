import {
	bufferToJson,
	parseXml,
	promisedMultipartRequest,
	removeBracesInclusive,
} from '#src/utils/helpers.js'
import {errorHandler} from '#src/utils/errorHandler.js'
import {readFile} from 'fs/promises'
import {
	XmlDocument,
	XsdValidator,
	xmlRegisterInputProvider,
	XmlBufferInputProvider,
} from 'libxml2-wasm'
import {xmlRegisterFsInputProviders} from 'libxml2-wasm/lib/nodejs.mjs'
const __dirname = import.meta.dirname

/**
 * @returns {string} Full URL for remote Schematron validation (multipart xml + schematron).
 * Uses `XML_TO_HTML_URL` as origin; path from `SCHEMATRON_VALIDATION_PATH` or `/validateSchematron`.
 */
function schematronValidationUrl() {
	const base = process.env.XML_TO_HTML_URL
	if (!base) {
		throw new Error('XML_TO_HTML_URL is required for validateSchematron')
	}
	let path = process.env.SCHEMATRON_VALIDATION_PATH ?? '/validateSchematron'
	if (!path.startsWith('/')) path = `/${path}`
	return new URL(path, base).href
}

/**
 * Validates an XML document against a given XSD schema.
 *
 * @param {Buffer|string} xml - The XML content to validate, as a Buffer or UTF-8 string.
 * @param {Buffer|string} xsd - The XSD schema to validate against, as a Buffer or UTF-8 string.
 * @returns {Promise<Array>} A promise that resolves to an array of validation error objects, or an empty array if valid.
 * @throws {Error} Throws an error if the input cannot be converted to a Buffer.
 */
export const validateWithXsd = async (xml, xsd) => {
	xmlRegisterFsInputProviders()

	const ensureBuffer = (input) => {
		try {
			return Buffer.isBuffer(input) ? input : Buffer.from(input, 'utf-8')
		} catch (err) {
			throw errorHandler(
				400,
				`Failed to convert input to Buffer: ${err.message}`,
			)
		}
	}

	const xmlBuffer = ensureBuffer(xml)
	const xsdBuffer = ensureBuffer(xsd)

	const xmlXsdBuffer = await readFile(`${__dirname}/xml.xsd`)
	const bufferProvider = new XmlBufferInputProvider({
		'http://www.w3.org/2001/xml.xsd': xmlXsdBuffer,
	})
	xmlRegisterInputProvider(bufferProvider)
	const schema = XmlDocument.fromBuffer(xsdBuffer, {url: __dirname + '/'})
	const validator = XsdValidator.fromDoc(schema)
	const xmlDoc = XmlDocument.fromBuffer(xmlBuffer, {url: __dirname + '/'})

	const validationErrors = []
	try {
		validator.validate(xmlDoc)
	} catch (err) {
		const details = err.details.map((error) => ({
			col: error.col,
			line: error.line,
			message: removeBracesInclusive(error.message),
		}))
		validationErrors.push(...details)
	}

	xmlDoc.dispose()
	validator.dispose()
	schema.dispose()

	return validationErrors
}

/**
 * Validates an XML string against a provided XSD schema and parses the XML into an object.
 *
 * @param {Buffer|string} xml - The XML content to validate and parse, as a Buffer or UTF-8 string.
 * @param {Buffer|string} xsd - The XSD schema to validate against, as a Buffer or UTF-8 string.
 * @returns {Promise<{errors: Array, validationErrors: Array}>}
 *   A promise that resolves to an object containing parsing errors (if any) and validation errors.
 */
export const validateXmlObject = async (xml, xsd) => {
	const validationResponse = {
		errors: [],
		validationErrors: [],
	}
	let xmlObject
	try {
		xmlObject = await parseXml(xml)
	} catch (err) {
		validationResponse.errors.push({
			...err,
			message: err.message,
			stack: err.stack,
		})
		return validationResponse
	}
	xmlObject.dispose()

	validationResponse.validationErrors = await validateWithXsd(xml, xsd)
	return validationResponse
}

/**
 * @typedef {import('#src/utils/helpers.js').FileInfo} FileInfo
 */
/**
 * Validates an XML file against a Schematron schema using a remote service.
 *
 * @async
 * @param {FileInfo} xmlFileInfo - Information about the XML file to validate.
 * @param {FileInfo} schematronFileInfo - Information about the Schematron file.
 * @returns {Promise<Object>} The result of the Schematron validation as a JSON object.
 * @throws {Error} Throws an error if the validation fails.
 */
export const validateSchematron = async (xmlFileInfo, schematronFileInfo) => {
	return await promisedMultipartRequest(
		schematronValidationUrl(),
		'POST',
		{
			xml: {
				content: xmlFileInfo.buffer,
				filename: xmlFileInfo.fileName,
				contentType: xmlFileInfo.fileType,
			},
			schematron: {
				content: schematronFileInfo.buffer,
				filename: schematronFileInfo.fileName,
				contentType: schematronFileInfo.fileType,
			},
		},
	)
		.then(bufferToJson)
		.catch((err) => {
			console.error('Error in Schematron validation', err)
			throw errorHandler(500, 'Error in validating XML with Schematron')
		})
}
